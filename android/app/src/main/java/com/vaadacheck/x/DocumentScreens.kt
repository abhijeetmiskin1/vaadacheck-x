package com.vaadacheck.x

import android.graphics.Bitmap
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Card
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import java.io.File
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

@Composable
fun DocumentAcquisition(
    case: LocalCase,
    version: Version,
    language: Language,
    busy: Boolean,
    onVersion: (Version) -> Unit,
    onPick: () -> Unit,
    onCamera: () -> Unit,
    onEvidence: () -> Unit,
    onMove: (Attachment, Int) -> Unit,
    onDelete: (Attachment) -> Unit,
) {
    val words = language::text
    val attachments = case.documents.filter { it.version == version }
    var removal by remember { mutableStateOf<Attachment?>(null) }
    Title(words("Add agreement pages", "समझौते के पृष्ठ जोड़ें"))
    VersionChoices(version, language, !busy, onVersion)
    Text(words("Lay each page flat in good light. Review every photo and add pages in order.",
        "हर पृष्ठ अच्छी रोशनी में समतल रखें। हर फ़ोटो देखें और पृष्ठ क्रम से जोड़ें।"))
    Primary(words("Open camera", "कैमरा खोलें"), !busy, onCamera)
    Secondary(words("Choose PDF or image", "PDF या तस्वीर चुनें"), !busy, onPick)
    Text(words("Page review is manual. Copy the exact quotation and enter what the written term says.",
        "पृष्ठ की समीक्षा स्वयं करें। सटीक उद्धरण और लिखी शर्त दर्ज करें।"))
    if (attachments.isNotEmpty()) {
        Title(words("Page order", "पृष्ठ क्रम"), small = true)
        attachments.forEachIndexed { index, attachment ->
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(12.dp)) {
                    Text("${index + 1}. ${attachment.name} • ${attachment.pages} ${words("page(s)", "पृष्ठ")}")
                    FlowActions(
                        words("Move up", "ऊपर करें") to (!busy && index > 0),
                        words("Move down", "नीचे करें") to (!busy && index < attachments.lastIndex),
                        words("Remove", "हटाएँ") to !busy,
                    ) {
                        when (it) {
                            0 -> onMove(attachment, -1)
                            1 -> onMove(attachment, 1)
                            2 -> removal = attachment
                        }
                    }
                }
            }
        }
        Primary(words("Review written terms", "लिखी शर्तों की समीक्षा करें"), !busy, onEvidence)
    }
    removal?.let { attachment ->
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { removal = null },
            title = { Text(words("Remove this document?", "यह दस्तावेज़ हटाएँ?")) },
            text = { Text(words("Its reviewed terms and understanding checks will also be removed.",
                "इससे जुड़े प्रमाण और समझ की जाँच भी हट जाएँगे।")) },
            confirmButton = {
                TextButton(onClick = { removal = null; onDelete(attachment) }) { Text(words("Remove", "हटाएँ")) }
            },
            dismissButton = { TextButton(onClick = { removal = null }) { Text(words("Cancel", "रद्द करें")) } },
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun EvidenceReview(
    case: LocalCase,
    version: Version,
    language: Language,
    documents: Documents,
    busy: Boolean,
    onSave: (WrittenTerm) -> Unit,
) {
    val words = language::text
    val entries = case.documents.filter { it.version == version }
    Title(words("Review written evidence", "लिखित प्रमाण देखें"))
    Text(words(version.label, version.hindi))
    if (entries.isEmpty()) {
        Text(words("Add a camera page, image or PDF before reviewing evidence.", "प्रमाण देखने के लिए कैमरा पृष्ठ, तस्वीर या PDF जोड़ें।"))
        return
    }

    var term by rememberSaveable { mutableStateOf(Term.PRINCIPAL) }
    TermChoices(term, language, !busy) { term = it }
    val existing = case.written[ReviewKey(version, term)]
    key(term, existing) {
        var selection by rememberSaveable { mutableStateOf(existing?.attachmentId ?: entries.first().id) }
        val attachment = entries.firstOrNull { it.id == selection } ?: entries.first()
        var page by rememberSaveable(attachment.id) {
            mutableStateOf(existing?.takeIf { it.attachmentId == attachment.id }?.page ?: 1)
        }
        var kind by rememberSaveable { mutableStateOf(existing?.kind ?: EvidenceKind.EXACT) }
        var value by rememberSaveable { mutableStateOf(existing?.value.orEmpty()) }
        var quote by rememberSaveable { mutableStateOf(existing?.quote.orEmpty()) }
        Title(words("Source document", "स्रोत दस्तावेज़"), small = true)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            entries.forEachIndexed { index, document ->
                FilterChip(attachment == document, {
                    if (selection != document.id) {
                        selection = document.id
                        quote = ""
                        value = ""
                    }
                },
                    label = { Text("${index + 1}. ${document.name.take(48)}") },
                    enabled = !busy, modifier = Modifier.heightIn(min = 48.dp))
            }
        }
        var previewReady by remember(attachment.id, page) { mutableStateOf(false) }
        DocumentPreview(case.id, attachment, page, documents, language) { previewReady = it }
        Text("${words("Page", "पृष्ठ")} $page / ${attachment.pages}")
        if (attachment.pages > 1) {
            FlowActions(words("Previous page", "पिछला पृष्ठ") to (!busy && page > 1),
                words("Next page", "अगला पृष्ठ") to (!busy && page < attachment.pages)) { index ->
                page += if (index == 0) -1 else 1
                quote = ""
                value = ""
            }
        }
        Title(words("What does the document say?", "दस्तावेज़ क्या कहता है?"), small = true)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf(
                EvidenceKind.EXACT to words("Exact", "सटीक"),
                EvidenceKind.CONDITIONAL to words("Conditional", "सशर्त"),
                EvidenceKind.AMBIGUOUS to words("Unclear", "अस्पष्ट"),
            ).forEach { (option, label) ->
                FilterChip(kind == option, { kind = option }, label = { Text(label) },
                    enabled = !busy, modifier = Modifier.heightIn(min = 48.dp))
            }
        }
        if (kind != EvidenceKind.AMBIGUOUS) TermValue(term, value, language, !busy) { value = it }
        OutlinedTextField(quote, { quote = it.take(500) }, label = { Text(words("Exact quotation from this page", "इस पृष्ठ का सटीक उद्धरण")) },
            modifier = Modifier.fillMaxWidth(), minLines = 2, enabled = !busy)
        val amount = if (kind == EvidenceKind.AMBIGUOUS) null else normalizedValue(term, value)
        Primary(words("Save written evidence", "लिखित प्रमाण सहेजें"), !busy && previewReady && quote.isNotBlank() &&
            (kind != EvidenceKind.EXACT || amount != null) && (value.isBlank() || kind == EvidenceKind.AMBIGUOUS || amount != null)) {
            onSave(WrittenTerm(term, amount, kind, attachment.id, page, quote.trim()))
        }
    }
}

@Composable
private fun DocumentPreview(
    caseId: String,
    document: Attachment,
    page: Int,
    documents: Documents,
    language: Language,
    onReady: (Boolean) -> Unit = {},
) {
    key(document.id, page) {
        var image by remember { mutableStateOf<Bitmap?>(null) }
        var failed by remember { mutableStateOf(false) }
        LaunchedEffect(Unit) {
            try {
                image = withContext(Dispatchers.IO) { documents.preview(caseId, document, page) }
                onReady(true)
            } catch (failure: CancellationException) {
                throw failure
            } catch (_: Exception) {
                failed = true
                onReady(false)
            }
        }
        val current = image
        when {
            current != null -> Image(current.asImageBitmap(),
                "${language.text("Agreement preview, page", "समझौता पूर्वावलोकन, पृष्ठ")} $page",
                Modifier.fillMaxWidth().height(300.dp))
            failed -> Text(language.text("Page preview unavailable.", "पृष्ठ पूर्वावलोकन उपलब्ध नहीं है।"))
            else -> Text(language.text("Loading page…", "पृष्ठ खुल रहा है…"))
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun FlowActions(vararg actions: Pair<String, Boolean>, select: (Int) -> Unit) {
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        actions.forEachIndexed { index, (name, enabled) ->
            TextButton(onClick = { select(index) }, enabled = enabled, modifier = Modifier.heightIn(min = 48.dp)) { Text(name) }
        }
    }
}

@Composable
fun CameraCapture(
    caseId: String,
    language: Language,
    documents: Documents,
    busy: Boolean,
    onAccept: (File) -> Unit,
) {
    val words = language::text
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current
    val executor = remember { ContextCompat.getMainExecutor(context) }
    val capture = remember { ImageCapture.Builder().build() }
    val pending = remember { CaptureDraft() }
    var photo by remember { mutableStateOf<File?>(null) }
    var showingPreview by remember { mutableStateOf(false) }
    var takingPhoto by remember { mutableStateOf(false) }
    var failed by remember { mutableStateOf(false) }
    Title(words("Capture agreement page", "समझौते का पृष्ठ कैप्चर करें"))
    if (failed) Text(words("Camera capture failed. Try again or choose a file.", "कैमरा कैप्चर विफल रहा। फिर कोशिश करें या फ़ाइल चुनें।"),
        color = MaterialTheme.colorScheme.error)
    DisposableEffect(Unit) {
        onDispose {
            pending.active = false
            if (!pending.transferred) pending.output?.delete()
        }
    }
    val current = photo
    if (current != null) {
        DocumentPreview(caseId, Attachment(current.name, "Camera page", Version.ORIGINAL, 1, false), 1, documents, language)
        Primary(words("Use this page", "यह पृष्ठ उपयोग करें"), !busy) {
            pending.transferred = true
            onAccept(current)
        }
        Secondary(words("Retake", "दोबारा लें"), !busy) {
            current.delete()
            pending.output = null
            pending.transferred = false
            photo = null
        }
    } else {
        val widget = remember {
            PreviewView(context).apply {
                implementationMode = PreviewView.ImplementationMode.COMPATIBLE
                contentDescription = words("Live camera preview", "कैमरे का लाइव दृश्य")
            }
        }
        DisposableEffect(lifecycle, widget) {
            val future = ProcessCameraProvider.getInstance(context)
            val preview = Preview.Builder().build()
            var open = true
            future.addListener({
                if (open) {
                    runCatching {
                        val provider = future.get()
                        preview.setSurfaceProvider(widget.surfaceProvider)
                        provider.bindToLifecycle(lifecycle, CameraSelector.DEFAULT_BACK_CAMERA, preview, capture)
                        showingPreview = true
                    }.onFailure { failed = true }
                }
            }, executor)
            onDispose {
                open = false
                if (future.isDone) runCatching { future.get().unbind(preview, capture) }
                showingPreview = false
            }
        }
        AndroidView({ widget }, Modifier.fillMaxWidth().height(300.dp))
        Primary(words("Capture page", "पृष्ठ कैप्चर करें"), showingPreview && !takingPhoto && !busy) {
            failed = false
            val file = runCatching { documents.cameraFile(caseId) }.getOrNull()
            if (file != null) {
                pending.output = file
                takingPhoto = true
                capture.targetRotation = widget.display.rotation
                capture.takePicture(ImageCapture.OutputFileOptions.Builder(file).build(), executor,
                    object : ImageCapture.OnImageSavedCallback {
                        override fun onImageSaved(result: ImageCapture.OutputFileResults) {
                            if (!pending.active) { file.delete(); return }
                            photo = file
                            takingPhoto = false
                        }

                        override fun onError(exception: ImageCaptureException) {
                            file.delete()
                            if (pending.active) {
                                failed = true
                                takingPhoto = false
                            }
                        }
                    })
            } else failed = true
        }
    }
}

private class CaptureDraft {
    var active = true
    var transferred = false
    var output: File? = null
}
