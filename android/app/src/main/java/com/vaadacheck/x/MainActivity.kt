package com.vaadacheck.x

import android.Manifest
import android.app.Application
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

private enum class Screen { HOME, CASE, DOCUMENTS, CAMERA, EVIDENCE, RESULTS, DIFF, RECEIPT, SETTINGS }

class VaadaApplication : Application() {
    val cases by lazy { CaseStore(this) }
    val documents by lazy { Documents(this) }
    val storageMutex = Mutex()
    private var cleaned = false

    fun cleanStorageOnce() {
        if (cleaned) return
        documents.cleanUp(cases)
        cleaned = true
    }
}

class MainActivity : ComponentActivity() {
    private lateinit var voice: LocalVoice
    private val vaadaApp get() = application as VaadaApplication
    private val cases get() = vaadaApp.cases
    private val documents get() = vaadaApp.documents

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        voice = LocalVoice(applicationContext)
        setContent { VaadaTheme { VaadaApp() } }
    }

    override fun onStop() {
        voice.cancel()
        super.onStop()
    }

    override fun onDestroy() {
        voice.close()
        super.onDestroy()
    }

    @Composable
    private fun VaadaApp() {
        val scope = rememberCoroutineScope()
        val prefs = remember { getSharedPreferences("settings", MODE_PRIVATE) }
        var language by rememberSaveable {
            mutableStateOf(Language.entries.firstOrNull { it.name == prefs.getString("language", "") } ?: Language.ENGLISH)
        }
        val hindi = language == Language.HINDI
        val words = language::text
        var screen by rememberSaveable { mutableStateOf(Screen.HOME) }
        var id by rememberSaveable { mutableStateOf<String?>(null) }
        var active by remember { mutableStateOf<LocalCase?>(null) }
        var saved by remember { mutableStateOf(emptyList<CaseListItem>()) }
        var draft by rememberSaveable { mutableStateOf("") }
        var caseName by rememberSaveable { mutableStateOf("") }
        var version by rememberSaveable { mutableStateOf(Version.ORIGINAL) }
        var busy by remember { mutableStateOf(true) }
        var notice by remember { mutableStateOf("") }
        var deleteId by rememberSaveable { mutableStateOf<String?>(null) }
        var exportText by rememberSaveable { mutableStateOf<String?>(null) }

        fun refresh() {
            scope.launch {
                try {
                    val caseId = id
                    val value = withContext(Dispatchers.IO) {
                        vaadaApp.storageMutex.withLock { cases.list() to caseId?.let(cases::load) }
                    }
                    saved = value.first
                    active = value.second
                    if (id != null && active == null) {
                        id = null
                        screen = Screen.HOME
                    }
                } catch (failure: CancellationException) {
                    throw failure
                } catch (_: Exception) {
                    notice = words("Saved cases could not be opened.", "सहेजे गए मामले नहीं खुल सके।")
                }
            }
        }

        fun <T> work(error: String, operation: () -> T, onSuccess: (T) -> Unit) {
            if (busy) return
            busy = true
            notice = ""
            scope.launch {
                try {
                    onSuccess(withContext(Dispatchers.IO) { vaadaApp.storageMutex.withLock { operation() } })
                } catch (failure: CancellationException) {
                    throw failure
                } catch (_: Exception) {
                    notice = error
                } finally {
                    busy = false
                }
            }
        }

        fun save(next: LocalCase, message: String = "") {
            work(words("Changes could not be saved.", "बदलाव सहेजे नहीं गए।"), { cases.save(next) }) {
                active = next
                notice = message
            }
        }

        fun go(next: Screen) {
            if (!busy) {
                voice.cancel()
                notice = ""
                screen = next
            }
        }

        fun openCase(caseId: String) {
            work(words("The case could not be opened.", "मामला नहीं खुल सका।"), { cases.load(caseId) }) { loaded ->
                if (loaded != null) {
                    id = loaded.id
                    active = loaded
                    draft = loaded.note
                    version = Version.ORIGINAL
                    screen = Screen.CASE
                }
            }
        }

        LaunchedEffect(Unit) {
            try {
                val caseId = id
                val (entries, restored) = withContext(Dispatchers.IO) {
                    vaadaApp.storageMutex.withLock {
                        vaadaApp.cleanStorageOnce()
                        cases.list() to caseId?.let(cases::load)
                    }
                }
                saved = entries
                active = restored
                if (restored == null) {
                    id = null
                    screen = Screen.HOME
                }
            } catch (failure: CancellationException) {
                throw failure
            } catch (_: Exception) {
                notice = words("Some saved data could not be opened.", "कुछ सहेजा हुआ डेटा नहीं खुल सका।")
            } finally {
                busy = false
            }
        }

        val selectDocument = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
            val current = active
            if (uri != null && current != null) {
                val target = version
                work(
                    words("File could not be opened. Use a PDF or image under 32 MB.", "फ़ाइल नहीं खुल सकी। 32 MB से छोटी PDF या तस्वीर चुनें।"),
                    {
                        val added = documents.import(current.id, uri, target)
                        val next = current.copy(documents = current.documents + added)
                        try {
                            cases.save(next)
                        } catch (failure: Exception) {
                            documents.remove(current.id, added)
                            throw failure
                        }
                        next
                    }
                ) { next ->
                    active = next
                    notice = words("Document ready for page review.", "दस्तावेज़ पृष्ठ समीक्षा के लिए तैयार है।")
                }
            }
        }
        val saveReceipt = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/plain")) { uri ->
            val content = exportText
            exportText = null
            if (uri != null && content != null) {
                work(words("The receipt could not be exported.", "रसीद निर्यात नहीं हो सकी।"), {
                    val output = contentResolver.openOutputStream(uri, "wt") ?: error("Destination unavailable")
                    output.bufferedWriter(Charsets.UTF_8).use { it.write(content) }
                }) { notice = words("Receipt exported.", "रसीद निर्यात हो गई।") }
            }
        }

        val requestCamera = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            if (granted) go(Screen.CAMERA) else {
                notice = words("Camera permission denied. You can choose a file instead.", "कैमरा अनुमति नहीं मिली। आप फ़ाइल चुन सकते हैं।")
            }
        }
        val listen = {
            notice = ""
            if (voice.canCheckSpeech()) voice.listen(language) { draft = it } else {
                notice = words("No verified on-device speech provider is available. Type below.",
                    "सत्यापित ऑफ़लाइन वाक् पहचान उपलब्ध नहीं है। नीचे लिखें।")
            }
        }
        val requestMicrophone = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            if (granted) listen() else {
                notice = words("Microphone permission denied. You can type instead.", "माइक अनुमति नहीं मिली। आप लिख सकते हैं।")
            }
        }

        fun back() {
            when (screen) {
                Screen.HOME -> Unit
                Screen.CASE, Screen.SETTINGS -> {
                    go(Screen.HOME)
                    if (!busy) {
                        id = null
                        active = null
                        refresh()
                    }
                }
                Screen.CAMERA, Screen.EVIDENCE -> go(Screen.DOCUMENTS)
                else -> go(Screen.CASE)
            }
        }

        BackHandler(screen != Screen.HOME || busy) { back() }
        Scaffold { padding ->
            Column(
                modifier = Modifier.fillMaxSize().padding(padding).imePadding(),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                val statusText = when (voice.status) {
                    VoiceStatus.IDLE -> ""
                    VoiceStatus.CHECKING -> words("Checking local voice…", "स्थानीय आवाज़ जाँची जा रही है…")
                    VoiceStatus.LISTENING -> words("Listening", "सुन रहे हैं")
                    VoiceStatus.TRANSCRIBING -> words("Transcribing", "लिख रहे हैं")
                    VoiceStatus.NEEDS_REVIEW -> words("Review the transcript before confirming a term.", "शर्त की पुष्टि से पहले प्रतिलेख देखें।")
                    VoiceStatus.SPEAKING -> words("Speaking", "बोल रहे हैं")
                    VoiceStatus.UNAVAILABLE -> words("The selected offline language voice is unavailable. Use text.", "चुनी हुई ऑफ़लाइन भाषा की आवाज़ उपलब्ध नहीं है। लिखकर जारी रखें।")
                    VoiceStatus.ERROR -> words("Voice operation ended. Retry or use text.", "आवाज़ प्रक्रिया रुकी। फिर कोशिश करें या लिखें।")
                }
                key(screen) {
                    Column(
                        modifier = Modifier.widthIn(max = 680.dp).fillMaxSize()
                            .verticalScroll(rememberScrollState()).padding(horizontal = 20.dp, vertical = 16.dp),
                        verticalArrangement = Arrangement.spacedBy(14.dp),
                    ) {
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically) {
                            Text("VaadaCheck X", color = MaterialTheme.colorScheme.primary, fontWeight = FontWeight.Bold)
                            if (screen != Screen.HOME) {
                                TextButton(onClick = ::back, enabled = !busy) { Text(words("Back", "वापस")) }
                            } else TextButton(onClick = { go(Screen.SETTINGS) }, enabled = !busy) {
                                Text(words("Settings", "सेटिंग्स"))
                            }
                        }
                        if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                        if (notice.isNotBlank() || statusText.isNotBlank()) {
                            Text(notice.ifBlank { statusText }, Modifier.semantics { liveRegion = LiveRegionMode.Polite })
                        }
                        val current = active
                        when {
                            screen == Screen.HOME -> {
                                Title(words("Check what was promised.", "जो वादा किया गया, उसे जाँचें।"))
                                Text(words("Compare your lender’s promise and the written agreement. Your cases stay on this device.",
                                    "ऋणदाता के वादे और लिखित समझौते की तुलना करें। आपके मामले इसी डिवाइस पर रहते हैं।"))
                                LanguageChoices(language) {
                                    language = it
                                    prefs.edit().putString("language", it.name).apply()
                                }
                                OutlinedTextField(caseName, { caseName = it.take(80) },
                                    label = { Text(words("Case name", "मामले का नाम")) }, modifier = Modifier.fillMaxWidth(),
                                    singleLine = true, enabled = !busy)
                                Primary(words("Start a case", "मामला शुरू करें"), enabled = !busy) {
                                    val next = LocalCase(label = caseName.trim().ifBlank { words("New case", "नया मामला") })
                                    work(words("The case could not be saved.", "मामला सहेजा नहीं गया।"), { cases.save(next) }) {
                                        id = next.id
                                        active = next
                                        draft = ""
                                        caseName = ""
                                        version = Version.ORIGINAL
                                        screen = Screen.CASE
                                    }
                                }
                                Title(words("Saved cases", "सहेजे गए मामले"), small = true)
                                if (saved.isEmpty()) Text(words("Your saved cases will appear here.", "आपके सहेजे गए मामले यहाँ दिखेंगे।"))
                                saved.forEach { entry ->
                                    Card(Modifier.fillMaxWidth()) {
                                        Column(Modifier.padding(14.dp)) {
                                            Text(entry.title, fontWeight = FontWeight.Medium)
                                            Secondary(words("Continue case", "मामला जारी रखें"), !busy) { openCase(entry.id) }
                                            TextButton(onClick = { deleteId = entry.id }, enabled = !busy) {
                                                Text(words("Delete case", "मामला हटाएँ"))
                                            }
                                        }
                                    }
                                }
                            }
                            screen == Screen.SETTINGS -> {
                                Title(words("Settings and privacy", "सेटिंग्स और गोपनीयता"))
                                LanguageChoices(language) {
                                    language = it
                                    prefs.edit().putString("language", it.name).apply()
                                }
                                Text(words("This app keeps case records and documents in its private storage. Export writes only to the location you choose.",
                                    "मामले और दस्तावेज़ ऐप के निजी संग्रह में रहते हैं। निर्यात केवल चुनी हुई जगह पर होता है।"))
                                Text(if (voice.canCheckSpeech()) words("On-device speech provider detected. Language availability is checked before listening.",
                                    "ऑफ़लाइन वाक् पहचान सेवा मिली। सुनने से पहले भाषा की उपलब्धता जाँची जाती है।")
                                else words("On-device speech provider unavailable on this device.", "इस डिवाइस पर ऑफ़लाइन वाक् पहचान उपलब्ध नहीं है।"))
                                Text(if (voice.installedVoice(language) != null) words("An installed offline voice is available for this language.",
                                    "इस भाषा की ऑफ़लाइन आवाज़ उपलब्ध है।")
                                else words("No installed offline voice available for this language.", "इस भाषा की ऑफ़लाइन आवाज़ उपलब्ध नहीं है।"))
                                Text(words("Hindi and mixed Hindi–English recognition may miss words or amounts. Review every term.",
                                    "हिन्दी और मिली-जुली हिन्दी–अंग्रेज़ी पहचान में शब्द या रकम छूट सकती है। हर शर्त देखें।"))
                            }
                            current == null -> Unit
                            screen == Screen.CASE -> CaseOverview(
                                case = current, language = language, draft = draft, onDraft = { draft = it.take(2000) },
                                activeVoice = voice.status in setOf(VoiceStatus.CHECKING, VoiceStatus.LISTENING, VoiceStatus.TRANSCRIBING),
                                partial = voice.partial, busy = busy, onVoice = {
                                    when {
                                        voice.status in setOf(VoiceStatus.CHECKING, VoiceStatus.LISTENING, VoiceStatus.TRANSCRIBING) -> voice.cancel()
                                        !voice.canCheckSpeech() -> listen()
                                        ContextCompat.checkSelfPermission(this@MainActivity, Manifest.permission.RECORD_AUDIO) ==
                                            PackageManager.PERMISSION_GRANTED -> listen()
                                        else -> requestMicrophone.launch(Manifest.permission.RECORD_AUDIO)
                                    }
                                },
                                onSaveDraft = { save(current.copy(note = draft.trim()), words("Notes saved.", "नोट सहेजे गए।")) },
                                onConfirm = { term, value -> save(current.withClaim(term, value),
                                    words("Confirmed promise saved.", "पुष्टि किया गया वादा सहेजा गया।")) },
                                onDocuments = { go(Screen.DOCUMENTS) }, onResults = { go(Screen.RESULTS) },
                                onDiff = { go(Screen.DIFF) }, onReceipt = { go(Screen.RECEIPT) },
                            )
                            screen == Screen.DOCUMENTS -> DocumentAcquisition(
                                current, version, language, busy,
                                onVersion = { version = it }, onPick = { selectDocument.launch(arrayOf("application/pdf", "image/*")) },
                                onCamera = {
                                    if (ContextCompat.checkSelfPermission(this@MainActivity, Manifest.permission.CAMERA) ==
                                        PackageManager.PERMISSION_GRANTED) go(Screen.CAMERA)
                                    else requestCamera.launch(Manifest.permission.CAMERA)
                                },
                                onEvidence = { go(Screen.EVIDENCE) },
                                onMove = { attachment, offset ->
                                    val order = current.documents.toMutableList()
                                    val index = order.indexOf(attachment)
                                    val matching = order.filter { it.version == version }
                                    val target = matching.getOrNull(matching.indexOf(attachment) + offset)?.let(order::indexOf)
                                    if (target != null) {
                                        order[index] = order[target]
                                        order[target] = attachment
                                        save(current.copy(documents = order))
                                    }
                                },
                                onDelete = { attachment ->
                                    val keys = current.written.filterValues { it.attachmentId == attachment.id }.keys
                                    val next = current.copy(documents = current.documents - attachment,
                                        written = current.written - keys, understanding = current.understanding - keys)
                                    work(words("The page could not be removed.", "पृष्ठ हटाया नहीं गया।"), {
                                        cases.save(next)
                                        runCatching { documents.remove(current.id, attachment) }
                                        next
                                    }) { active = it }
                                },
                            )
                            screen == Screen.CAMERA -> CameraCapture(
                                current.id, language, documents, busy, onAccept = { file ->
                                    val target = version
                                    work(words("The photo could not be saved.", "फ़ोटो सहेजी नहीं गई।"), {
                                        val added = documents.validateCamera(file, target)
                                        val next = current.copy(documents = current.documents + added)
                                        cases.save(next)
                                        next
                                    }) {
                                        active = it
                                        screen = Screen.DOCUMENTS
                                        notice = words("Camera page saved.", "कैमरा पृष्ठ सहेजा गया।")
                                    }
                                },
                            )
                            screen == Screen.EVIDENCE -> EvidenceReview(
                                current, version, language, documents, busy,
                                onSave = { written ->
                                    save(current.withWritten(version, written), words("Written evidence saved.", "लिखित प्रमाण सहेजा गया।"))
                                },
                            )
                            screen == Screen.RESULTS -> ResultsReview(
                                current, version, language, voice, busy,
                                selectVersion = { version = it },
                                onAnswer = { term, answer ->
                                    val next = current.copy(understanding = current.understanding + (ReviewKey(version, term) to answer))
                                    save(next)
                                },
                                onEvidence = { go(Screen.EVIDENCE) },
                            )
                            screen == Screen.DIFF -> RevisionReview(current, language)
                            screen == Screen.RECEIPT -> {
                                Title(words("Clarification and receipt", "स्पष्टीकरण और रसीद"))
                                val receipt = caseReceipt(current, language)
                                Text(receipt)
                                Primary(words("Export receipt", "रसीद निर्यात करें"), !busy) {
                                    exportText = receipt
                                    saveReceipt.launch("vaadacheck-receipt.txt")
                                }
                            }
                        }
                    }
                }
            }
        }
        deleteId?.let { target ->
            AlertDialog(
                onDismissRequest = { deleteId = null },
                title = { Text(words("Delete this case?", "यह मामला हटाएँ?")) },
                text = { Text(words("This removes the case and its private document copies from this device.",
                    "इससे मामला और उसकी निजी दस्तावेज़ प्रतियाँ इस डिवाइस से हट जाएँगी।")) },
                confirmButton = {
                    TextButton(onClick = {
                        deleteId = null
                        work(words("The case could not be deleted.", "मामला हटाया नहीं गया।"), {
                            documents.removeCase(target)
                            cases.delete(target)
                        }) {
                            saved = saved.filterNot { it.id == target }
                            notice = words("Case deleted.", "मामला हटा दिया गया।")
                        }
                    }) { Text(words("Delete", "हटाएँ")) }
                },
                dismissButton = { TextButton(onClick = { deleteId = null }) { Text(words("Cancel", "रद्द करें")) } },
            )
        }
    }
}

@Composable
private fun VaadaTheme(content: @Composable () -> Unit) {
    val colors = if (isSystemInDarkTheme()) darkColorScheme(
        primary = Color(0xFF88D7B4), secondary = Color(0xFFE2C486), background = Color(0xFF1C2420),
        surface = Color(0xFF1C2420), surfaceVariant = Color(0xFF313C36),
    ) else lightColorScheme(
        primary = Color(0xFF08664B), onPrimary = Color.White, primaryContainer = Color(0xFFD7EEE3),
        secondary = Color(0xFF765814), background = Color(0xFFF9F6EF), surface = Color(0xFFF9F6EF),
        surfaceVariant = Color(0xFFF0EBDE), onSurface = Color(0xFF252B27), onSurfaceVariant = Color(0xFF435149),
    )
    MaterialTheme(colorScheme = colors, content = content)
}

@Composable
fun Title(text: String, small: Boolean = false) {
    Text(text, Modifier.semantics { heading() }, style = if (small) MaterialTheme.typography.titleLarge
        else MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.SemiBold)
}

@Composable
fun Primary(label: String, enabled: Boolean = true, action: () -> Unit) {
    Button(action, Modifier.fillMaxWidth().heightIn(min = 48.dp), enabled) { Text(label) }
}

@Composable
fun Secondary(label: String, enabled: Boolean = true, action: () -> Unit) {
    OutlinedButton(action, Modifier.fillMaxWidth().heightIn(min = 48.dp), enabled) { Text(label) }
}

@Composable
private fun LanguageChoices(language: Language, change: (Language) -> Unit) {
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Language.entries.forEach {
            FilterChip(it == language, { change(it) }, label = { Text(it.flag) }, modifier = Modifier.heightIn(min = 48.dp))
        }
    }
}
