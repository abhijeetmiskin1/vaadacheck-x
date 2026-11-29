package com.vaadacheck.x

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp

@Composable
fun CaseOverview(
    case: LocalCase,
    language: Language,
    draft: String,
    onDraft: (String) -> Unit,
    activeVoice: Boolean,
    partial: String,
    busy: Boolean,
    onVoice: () -> Unit,
    onSaveDraft: () -> Unit,
    onConfirm: (Term, String) -> Unit,
    onDocuments: () -> Unit,
    onResults: () -> Unit,
    onDiff: () -> Unit,
    onReceipt: () -> Unit,
) {
    val words = language::text
    val hindi = language == Language.HINDI
    var term by rememberSaveable { mutableStateOf(Term.PRINCIPAL) }
    var value by rememberSaveable(term) { mutableStateOf(case.claims[term]?.value.orEmpty()) }
    var pending by rememberSaveable { mutableStateOf<String?>(null) }
    Title(case.label)
    Text(words("What did the lender promise you?", "ऋणदाता ने आपसे क्या वादा किया?"))
    Primary(if (activeVoice) words("Cancel listening", "सुनना रद्द करें") else words("Start listening", "सुनना शुरू करें"), !busy, onVoice)
    if (partial.isNotBlank()) Text(partial, Modifier.semantics { liveRegion = LiveRegionMode.Polite })
    OutlinedTextField(draft, onDraft, label = { Text(words("Editable transcript or notes", "संपादन योग्य प्रतिलेख या नोट")) },
        modifier = Modifier.fillMaxWidth(), minLines = 2, maxLines = 5, enabled = !busy && !activeVoice)
    Secondary(words("Save notes", "नोट सहेजें"), !busy && draft.trim() != case.note, onSaveDraft)
    Title(words("Confirm a reported promise", "बताए गए वादे की पुष्टि करें"), small = true)
    Text(words("Select a category and enter the exact amount or condition.", "श्रेणी चुनें और सटीक रकम या शर्त लिखें।"))
    TermChoices(term, language, !busy && !activeVoice) { term = it }
    TermValue(term, value, language, !busy && !activeVoice) { value = it }
    val normalized = normalizedValue(term, value)
    if (term.unit == "INR" && value.isNotBlank() && normalized == null) {
        Text(words("Enter an amount such as 1,00,000 or 3,000.50.", "1,00,000 या 3,000.50 जैसी रकम लिखें।"))
    }
    Primary(words("Review promise", "वादा देखें"), !busy && !activeVoice && normalized != null) { pending = normalized }
    if (case.claims.isNotEmpty()) {
        Title(words("What was promised", "क्या वादा किया गया"), small = true)
        case.claims.values.forEach { claim ->
            Text("${termLabel(claim.category, language)} • ${displayValue(claim.category, claim.value, hindi)}")
        }
    }
    Primary(words("Camera or upload", "कैमरा या अपलोड"), !busy, onDocuments)
    Secondary(words("Verification results", "जाँच के परिणाम"), !busy, onResults)
    Secondary(words("Compare agreements", "समझौतों की तुलना करें"), !busy, onDiff)
    Secondary(words("Clarification and receipt", "स्पष्टीकरण और रसीद"), !busy, onReceipt)
    pending?.let { amount ->
        AlertDialog(
            onDismissRequest = { pending = null },
            title = { Text(words("Confirm this promise?", "इस वादे की पुष्टि करें?")) },
            text = { Text("${termLabel(term, language)} • ${displayValue(term, amount, hindi)}") },
            confirmButton = {
                TextButton(onClick = {
                    pending = null
                    onConfirm(term, amount)
                }) { Text(words("Confirm promise", "वादे की पुष्टि करें")) }
            },
            dismissButton = { TextButton(onClick = { pending = null }) { Text(words("Edit", "संपादित करें")) } },
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun TermChoices(selected: Term, language: Language, enabled: Boolean = true, change: (Term) -> Unit) {
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Term.entries.forEach {
            FilterChip(selected == it, { change(it) }, label = { Text(termLabel(it, language)) },
                enabled = enabled, modifier = Modifier.heightIn(min = 48.dp))
        }
    }
}

@Composable
fun TermValue(term: Term, value: String, language: Language, enabled: Boolean, change: (String) -> Unit) {
    val words = language::text
    if (term.unit == "INR") {
        OutlinedTextField(value, { change(it.take(36)) }, label = { Text(words("Amount in rupees", "रकम रुपये में")) },
            modifier = Modifier.fillMaxWidth(), singleLine = true, enabled = enabled,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
    } else {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(value == "optional", { change("optional") }, label = { Text(words("Optional", "वैकल्पिक")) },
                enabled = enabled, modifier = Modifier.heightIn(min = 48.dp))
            FilterChip(value == "required", { change("required") }, label = { Text(words("Required", "अनिवार्य")) },
                enabled = enabled, modifier = Modifier.heightIn(min = 48.dp))
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun VersionChoices(selected: Version, language: Language, enabled: Boolean, change: (Version) -> Unit) {
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Version.entries.forEach {
            FilterChip(selected == it, { change(it) }, label = { Text(language.text(it.label, it.hindi)) },
                enabled = enabled, modifier = Modifier.heightIn(min = 48.dp))
        }
    }
}

@Composable
fun ResultsReview(
    case: LocalCase,
    version: Version,
    language: Language,
    voice: LocalVoice,
    busy: Boolean,
    selectVersion: (Version) -> Unit,
    onAnswer: (Term, Boolean) -> Unit,
    onEvidence: () -> Unit,
) {
    val words = language::text
    val hindi = language == Language.HINDI
    Title(words("Verification results", "जाँच के परिणाम"))
    VersionChoices(version, language, !busy, selectVersion)
    val findings = compareTerms(case.claims, case.terms(version))
    val inputVoice = voice.installedVoice(language)
    if (findings.isEmpty()) Text(words("Confirm a promise or review a written term to start.", "शुरू करने के लिए किसी वादे की पुष्टि या लिखी शर्त की समीक्षा करें।"))
    if (inputVoice == null) Text(words("Text explanations are available. No installed offline voice was found for this language.",
        "लिखित स्पष्टीकरण उपलब्ध हैं। इस भाषा की ऑफ़लाइन आवाज़ नहीं मिली।"))
    findings.forEach { finding ->
        key(version, finding.category, finding.written) {
            val term = finding.category
            val evidence = finding.written
            val file = case.documents.find { it.id == evidence?.attachmentId }
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(termLabel(term, language), fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.titleLarge)
                    Text(words(finding.status.label, finding.status.hindi), color = MaterialTheme.colorScheme.primary)
                    Text(words("Promised", "वादा") + " • " + displayValue(term, finding.claim?.value, hindi))
                    Text(words("Written", "लिखा") + " • " + displayValue(term, evidence?.value, hindi))
                    if (evidence != null && file != null) {
                        Text(evidence.quote)
                        Text("${file.name} • ${words("Page", "पृष्ठ")} ${evidence.page}")
                    }
                    if (inputVoice != null) {
                        Secondary(words("Replay explanation", "स्पष्टीकरण सुनें"), !busy) {
                            voice.speak(explain(finding, language), language)
                        }
                        if (voice.status == VoiceStatus.SPEAKING || voice.status == VoiceStatus.CHECKING) {
                            Secondary(words("Stop speaking", "बोलना रोकें"), !busy, voice::cancel)
                        }
                    }
                    if (evidence?.kind == EvidenceKind.EXACT) {
                        Title(words("Understanding check", "समझ की जाँच"), small = true)
                        Text(words("What does the agreement say?", "समझौते में क्या लिखा है?"))
                        var answer by rememberSaveable { mutableStateOf("") }
                        TermValue(term, answer, language, !busy) { answer = it }
                        val check = checkUnderstanding(finding, answer)
                        Secondary(words("Check my answer", "मेरा उत्तर जाँचें"), !busy && check != null) {
                            check?.let { onAnswer(term, it) }
                        }
                        val understood = case.understanding[ReviewKey(version, term)]
                        if (understood != null) {
                            Text(if (understood) words("You identified the written term.", "आपने लिखी शर्त पहचान ली।")
                            else words("Read the quotation and try again.", "उद्धरण पढ़ें और फिर कोशिश करें।"),
                                Modifier.semantics { liveRegion = LiveRegionMode.Polite })
                        }
                    }
                }
            }
        }
    }
    Secondary(words("Review or correct evidence", "प्रमाण देखें या सुधारें"), !busy, onEvidence)
    Text(words("Compare these results with the agreement before signing.", "हस्ताक्षर से पहले परिणामों की तुलना समझौते से करें।"))
}

@Composable
fun RevisionReview(case: LocalCase, language: Language) {
    val hindi = language == Language.HINDI
    val words = language::text
    val original = case.terms(Version.ORIGINAL)
    val revised = case.terms(Version.REVISED)
    Title(words("Compare agreements", "समझौतों की तुलना करें"))
    if (revised.isEmpty()) {
        Text(words("Review terms from a revised document to compare the agreements.", "तुलना के लिए संशोधित दस्तावेज़ की शर्तें देखें।"))
    }
    compareRevisions(case.claims, original, revised).forEach { result ->
        val term = result.category
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(termLabel(term, language), fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.titleLarge)
                Text(words(result.status.label, result.status.hindi), color = MaterialTheme.colorScheme.primary)
                Text(words("Original", "मूल") + " • " + displayValue(term, original[term]?.value, hindi))
                Text(words("Revised", "संशोधित") + " • " + displayValue(term, revised[term]?.value, hindi))
                revised[term]?.let { Text("${words("Revised page", "संशोधित पृष्ठ")} ${it.page} • ${it.quote}") }
                if (result.current.conflictedWithPromise == true) {
                    Text(words("Still differs from the confirmed promise.", "पुष्टि किए गए वादे से अब भी अलग है।"))
                }
            }
        }
    }
}

private fun explain(finding: Finding, language: Language): String {
    val term = finding.category
    val hindi = language == Language.HINDI
    val promise = spokenValue(term, finding.claim?.value, hindi)
    val written = spokenValue(term, finding.written?.value, hindi)
    val heading = termLabel(term, language)
    return if (hindi) "$heading। ${finding.status.hindi}। वादा: $promise। समझौता: $written।"
    else "$heading. ${finding.status.label}. Reported promise: $promise. Written agreement: $written."
}

fun caseReceipt(case: LocalCase, language: Language): String = buildString {
    val words = language::text
    val hindi = language == Language.HINDI
    appendLine(case.label)
    appendLine(words("Agreement review receipt", "समझौता समीक्षा रसीद"))
    val version = if (Version.REVISED in case.documents.map(Attachment::version)) Version.REVISED else Version.ORIGINAL
    appendLine(words(version.label, version.hindi))
    appendLine()
    val findings = compareTerms(case.claims, case.terms(version))
    if (findings.isEmpty()) appendLine(words("No reviewed terms.", "कोई समीक्षित शर्त नहीं।"))
    findings.forEach { finding ->
        val term = finding.category
        appendLine("${termLabel(term, language)} • ${words(finding.status.label, finding.status.hindi)}")
        appendLine("${words("Promised", "वादा")} • ${displayValue(term, finding.claim?.value, hindi)}")
        appendLine("${words("Written", "लिखा")} • ${displayValue(term, finding.written?.value, hindi)}")
        finding.written?.let { evidence ->
            case.documents.find { it.id == evidence.attachmentId }?.let { file ->
                appendLine("${file.name} • ${words("Page", "पृष्ठ")} ${evidence.page} • “${evidence.quote}”")
            }
        }
        if (finding.status != FindingStatus.MATCHED) {
            appendLine(words("Ask the lender to clarify this term and point to the written clause.",
                "ऋणदाता से इस शर्त का स्पष्टीकरण और लिखित धारा माँगें।"))
        }
        appendLine()
    }
}

fun termLabel(term: Term, language: Language) = language.text(term.title, term.hindi)
