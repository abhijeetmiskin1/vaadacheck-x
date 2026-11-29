package com.vaadacheck.x

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.pdf.PdfRenderer
import android.media.ExifInterface
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.provider.OpenableColumns
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.util.UUID
import kotlin.math.ceil
import kotlin.math.max

enum class Version(val label: String, val hindi: String) {
    ORIGINAL("Original agreement", "मूल समझौता"),
    REVISED("Revised agreement", "संशोधित समझौता"),
}

data class Attachment(val id: String, val name: String, val version: Version, val pages: Int, val pdf: Boolean)
data class ReviewKey(val version: Version, val category: Term)

data class LocalCase(
    val id: String = UUID.randomUUID().toString(),
    val label: String,
    val note: String = "",
    val claims: Map<Term, Claim> = emptyMap(),
    val documents: List<Attachment> = emptyList(),
    val written: Map<ReviewKey, WrittenTerm> = emptyMap(),
    val understanding: Map<ReviewKey, Boolean> = emptyMap(),
) {
    fun terms(version: Version): Map<Term, WrittenTerm> =
        written.filterKeys { it.version == version }.values.associateBy(WrittenTerm::category)

    fun withClaim(term: Term, normalized: String): LocalCase {
        val previous = claims[term]
        if (previous?.value == normalized) return this
        val updated = previous?.copy(value = normalized, revision = previous.revision + 1)
            ?: Claim(term, normalized)
        return copy(claims = claims + (term to updated))
    }

    fun withWritten(version: Version, term: WrittenTerm): LocalCase {
        require(documents.any { it.id == term.attachmentId && it.version == version && term.page in 1..it.pages })
        val key = ReviewKey(version, term.category)
        if (written[key] == term) return this
        return copy(written = written + (key to term), understanding = understanding - key)
    }
}

data class CaseListItem(val id: String, val title: String)

class CaseStore(context: Context) : SQLiteOpenHelper(context, "cases.db", null, 1) {
    override fun onCreate(db: SQLiteDatabase) = db.execSQL(
        "CREATE TABLE cases (id TEXT PRIMARY KEY, label TEXT NOT NULL, updated INTEGER NOT NULL, payload TEXT NOT NULL)"
    )

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) =
        error("Case database migration required")

    fun list(): List<CaseListItem> = readableDatabase.query(
        "cases", arrayOf("id", "label"), null, null, null, null, "updated DESC"
    ).use { cursor ->
        buildList {
            while (cursor.moveToNext()) add(CaseListItem(cursor.getString(0), cursor.getString(1)))
        }
    }

    fun load(id: String): LocalCase? = readableDatabase.query(
        "cases", arrayOf("payload"), "id = ?", arrayOf(id), null, null, null
    ).use { cursor -> if (cursor.moveToFirst()) JSONObject(cursor.getString(0)).decodeCase() else null }

    fun save(case: LocalCase) {
        val values = ContentValues().apply {
            put("id", case.id)
            put("label", case.label)
            put("updated", System.currentTimeMillis())
            put("payload", case.encode().toString())
        }
        writableDatabase.insertWithOnConflict("cases", null, values, SQLiteDatabase.CONFLICT_REPLACE)
            .also { check(it != -1L) }
    }

    fun delete(id: String) {
        writableDatabase.delete("cases", "id = ?", arrayOf(id))
    }

    private fun LocalCase.encode() = JSONObject()
        .put("id", id).put("label", label).put("note", note)
        .put("claims", JSONArray(claims.values.map {
            JSONObject().put("term", it.category.name).put("value", it.value)
                .put("id", it.id).put("revision", it.revision)
        }))
        .put("documents", JSONArray(documents.map {
            JSONObject().put("id", it.id).put("name", it.name).put("version", it.version.name)
                .put("pages", it.pages).put("pdf", it.pdf)
        }))
        .put("written", JSONArray(written.map { (key, term) ->
            JSONObject().put("version", key.version.name).put("term", term.category.name)
                .put("value", term.value ?: JSONObject.NULL).put("kind", term.kind.name)
                .put("attachment", term.attachmentId).put("page", term.page).put("quote", term.quote)
        }))
        .put("understanding", JSONArray(understanding.map { (key, understood) ->
            JSONObject().put("version", key.version.name).put("term", key.category.name)
                .put("understood", understood)
        }))

    private fun JSONObject.decodeCase() = LocalCase(
        id = getString("id"),
        label = getString("label"),
        note = getString("note"),
        claims = getJSONArray("claims").objects().map {
            Claim(Term.valueOf(it.getString("term")), it.getString("value"), it.getString("id"), it.getInt("revision"))
        }.associateBy(Claim::category),
        documents = getJSONArray("documents").objects().map {
            Attachment(it.getString("id"), it.getString("name"), Version.valueOf(it.getString("version")),
                it.getInt("pages"), it.getBoolean("pdf"))
        },
        written = getJSONArray("written").objects().associate {
            val term = Term.valueOf(it.getString("term"))
            ReviewKey(Version.valueOf(it.getString("version")), term) to WrittenTerm(
                term, if (it.isNull("value")) null else it.getString("value"),
                EvidenceKind.valueOf(it.getString("kind")), it.getString("attachment"), it.getInt("page"),
                it.getString("quote"),
            )
        },
        understanding = getJSONArray("understanding").objects().associate {
            ReviewKey(Version.valueOf(it.getString("version")), Term.valueOf(it.getString("term"))) to
                it.getBoolean("understood")
        },
    )

    private fun JSONArray.objects() = List(length(), ::getJSONObject)
}

class Documents(private val context: Context) {
    private val root = File(context.filesDir, "documents")

    fun cameraFile(caseId: String): File = caseDirectory(caseId).let {
        File(it, UUID.randomUUID().toString())
    }

    fun validateCamera(file: File, version: Version): Attachment {
        checkImage(file)
        return Attachment(file.name, "Camera page", version, 1, false)
    }

    fun import(caseId: String, uri: Uri, version: Version): Attachment {
        val resolver = context.contentResolver
        val name = resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
            ?.use { if (it.moveToFirst()) it.getString(0) else null }.orEmpty()
            .filterNot(Char::isISOControl).take(120).ifBlank { "Imported document" }
        val file = cameraFile(caseId)
        try {
            val source = resolver.openInputStream(uri) ?: throw IOException("Document not available")
            source.use { input ->
                file.outputStream().use { output ->
                    val buffer = ByteArray(32 * 1024)
                    var length = 0L
                    while (true) {
                        val read = input.read(buffer)
                        if (read < 0) break
                        length += read
                        if (length > MAX_DOCUMENT_BYTES) throw IOException("Document exceeds 32 MB")
                        output.write(buffer, 0, read)
                    }
                }
            }
            val pdf = file.inputStream().use {
                val header = ByteArray(5)
                it.read(header) == header.size && String(header, Charsets.US_ASCII) == "%PDF-"
            }
            val pages = if (pdf) withPdf(file) { it.pageCount } else {
                checkImage(file)
                1
            }
            require(pages in 1..100)
            return Attachment(file.name, name, version, pages, pdf)
        } catch (failure: Exception) {
            file.delete()
            throw failure
        }
    }

    fun preview(caseId: String, attachment: Attachment, page: Int): Bitmap {
        val file = File(caseDirectory(caseId), attachment.id)
        if (attachment.pdf) return withPdf(file) { pdf ->
            pdf.openPage(page - 1).use { renderPage ->
                val ratio = minOf(2f, 1400f / max(renderPage.width, renderPage.height))
                Bitmap.createBitmap(max(1, (renderPage.width * ratio).toInt()),
                    max(1, (renderPage.height * ratio).toInt()), Bitmap.Config.ARGB_8888).also { bitmap ->
                    bitmap.eraseColor(Color.WHITE)
                    renderPage.render(bitmap, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                }
            }
        }
        val bounds = checkImage(file)
        val sample = Integer.highestOneBit(max(1, ceil(max(bounds.outWidth, bounds.outHeight) / 1400.0).toInt()))
        val bitmap = BitmapFactory.decodeFile(file.path, BitmapFactory.Options().apply { inSampleSize = sample })
            ?: throw IOException("Image cannot be opened")
        val orientation = runCatching {
            ExifInterface(file.path).getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL)
        }.getOrDefault(ExifInterface.ORIENTATION_NORMAL)
        val transform = Matrix()
        when (orientation) {
            ExifInterface.ORIENTATION_FLIP_HORIZONTAL -> transform.setScale(-1f, 1f)
            ExifInterface.ORIENTATION_ROTATE_180 -> transform.setRotate(180f)
            ExifInterface.ORIENTATION_FLIP_VERTICAL -> transform.setScale(1f, -1f)
            ExifInterface.ORIENTATION_TRANSPOSE -> { transform.setRotate(90f); transform.postScale(-1f, 1f) }
            ExifInterface.ORIENTATION_ROTATE_90 -> transform.setRotate(90f)
            ExifInterface.ORIENTATION_TRANSVERSE -> { transform.setRotate(270f); transform.postScale(-1f, 1f) }
            ExifInterface.ORIENTATION_ROTATE_270 -> transform.setRotate(270f)
        }
        if (transform.isIdentity) return bitmap
        return Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, transform, true).also {
            if (it !== bitmap) bitmap.recycle()
        }
    }

    fun remove(caseId: String, attachment: Attachment) {
        val owned = File(caseDirectory(caseId), attachment.id)
        if (owned.exists() && !owned.delete()) throw IOException("Document could not be removed")
    }

    fun removeCase(caseId: String) {
        val owned = File(root, caseId)
        if (owned.exists() && !owned.deleteRecursively()) throw IOException("Case files could not be removed")
    }

    /** Removes files left by canceled capture/import or an interrupted case write. */
    fun cleanUp(store: CaseStore) {
        val cases = store.list().mapNotNull { store.load(it.id) }.associateBy(LocalCase::id)
        root.listFiles().orEmpty().filter(File::isDirectory).forEach { directory ->
            val case = cases[directory.name]
            if (case == null) directory.deleteRecursively() else {
                val keep = case.documents.map(Attachment::id).toSet()
                directory.listFiles().orEmpty().filter { it.name !in keep }.forEach(File::delete)
            }
        }
    }

    private fun caseDirectory(id: String): File = File(root, id).apply {
        if (!isDirectory && !mkdirs()) throw IOException("Case folder unavailable")
    }

    private fun checkImage(file: File): BitmapFactory.Options = BitmapFactory.Options().apply {
        inJustDecodeBounds = true
        BitmapFactory.decodeFile(file.path, this)
        require(outWidth in 1..20000 && outHeight in 1..20000)
    }

    private inline fun <T> withPdf(file: File, useRenderer: (PdfRenderer) -> T): T {
        val descriptor = ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY)
        val renderer = try {
            PdfRenderer(descriptor)
        } catch (failure: Exception) {
            descriptor.close()
            throw failure
        }
        return renderer.use(useRenderer)
    }

    private companion object {
        const val MAX_DOCUMENT_BYTES = 32L * 1024 * 1024
    }
}
