package com.vaadacheck.x

import java.math.BigDecimal
import java.math.BigInteger
import java.text.NumberFormat
import java.util.Locale
import java.util.UUID

enum class Term(val key: String, val title: String, val hindi: String, val unit: String = "INR") {
    PRINCIPAL("principal", "Loan principal", "ऋण राशि"),
    PROCESSING_FEE("processing_fee", "Processing fee", "प्रोसेसिंग शुल्क"),
    INSURANCE("insurance", "Insurance", "बीमा", "condition"),
    ADMINISTRATION_FEE("administration_fee", "Administration fee", "प्रशासन शुल्क"),
}

enum class FindingStatus(val label: String, val hindi: String) {
    MATCHED("Matches", "मेल खाता है"),
    CONTRADICTED("Differs", "अलग है"),
    CONDITIONAL("Has a condition", "शर्त लागू है"),
    AMBIGUOUS("Unclear written term", "लिखी शर्त अस्पष्ट है"),
    NOT_FOUND("No reviewed evidence", "समीक्षित प्रमाण नहीं"),
    ADDITIONAL_TERM("Additional written term", "अतिरिक्त लिखी शर्त"),
}

enum class RevisionStatus(val label: String, val hindi: String) {
    RESOLVED("Resolved in revised agreement", "संशोधित समझौते में अंतर दूर हुआ"),
    UNCHANGED("Unchanged", "कोई बदलाव नहीं"),
    NEW_ADDITIONAL_TERM("New additional term", "नई अतिरिक्त शर्त"),
    CHANGED("Changed", "बदला हुआ"),
    UNCERTAIN("Revised evidence is incomplete", "संशोधित प्रमाण अधूरा है"),
}

enum class EvidenceKind { EXACT, CONDITIONAL, AMBIGUOUS }

data class Claim(
    val category: Term,
    val value: String,
    val id: String = UUID.randomUUID().toString(),
    val revision: Int = 1,
)

data class WrittenTerm(
    val category: Term,
    val value: String?,
    val kind: EvidenceKind,
    val attachmentId: String,
    val page: Int,
    val quote: String,
)

data class Finding(val category: Term, val claim: Claim?, val written: WrittenTerm?, val status: FindingStatus) {
    val conflictedWithPromise: Boolean?
        get() = claim?.let { status == FindingStatus.CONTRADICTED }
}

data class Revision(val category: Term, val status: RevisionStatus, val current: Finding)

private val amountPattern = Regex(
    """(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})(?:\.[0-9]{1,2})?"""
)
private val currencyPrefix = Regex("^(?:INR|₹|Rs\\.?)\\s*", RegexOption.IGNORE_CASE)
private val currencySuffix = Regex("\\s*(?:INR|rupees?|रुपये|रुपए)$", RegexOption.IGNORE_CASE)

/** Accepts explicitly entered values. Speech transcripts and quotes never populate this field. */
fun normalizedAmount(raw: String): String? {
    val ascii = raw.trim().map { character ->
        val digit = Character.digit(character, 10)
        if (digit < 0) character else '0' + digit
    }.joinToString("")
    val amount = ascii.replace(currencyPrefix, "").replace(currencySuffix, "")
    if (amount.length > 25 || !amountPattern.matches(amount)) return null
    return amount.replace(",", "").toBigDecimalOrNull()
        ?.takeIf { it <= BigDecimal("999999999999.99") }
        ?.stripTrailingZeros()?.toPlainString()
}

fun normalizedValue(term: Term, raw: String): String? =
    if (term.unit == "INR") normalizedAmount(raw)
    else raw.lowercase(Locale.ROOT).takeIf { it in setOf("optional", "required") }

fun compareTerms(claims: Map<Term, Claim>, written: Map<Term, WrittenTerm>): List<Finding> =
    Term.entries.filter { it in claims || it in written }.map { term ->
        val promise = claims[term]
        val actual = written[term]
        val status = when {
            actual == null -> FindingStatus.NOT_FOUND
            actual.kind == EvidenceKind.CONDITIONAL -> FindingStatus.CONDITIONAL
            actual.kind == EvidenceKind.AMBIGUOUS -> FindingStatus.AMBIGUOUS
            promise == null -> FindingStatus.ADDITIONAL_TERM
            actual.value == promise.value -> FindingStatus.MATCHED
            else -> FindingStatus.CONTRADICTED
        }
        Finding(term, promise, actual, status)
    }

fun compareRevisions(
    claims: Map<Term, Claim>,
    original: Map<Term, WrittenTerm>,
    revised: Map<Term, WrittenTerm>,
): List<Revision> {
    val before = compareTerms(claims, original).associateBy(Finding::category)
    val after = compareTerms(claims, revised).associateBy(Finding::category)
    return Term.entries.filter { it in before || it in after }.map { term ->
        val previous = before[term]
        val current = after[term] ?: Finding(term, claims[term], null, FindingStatus.NOT_FOUND)
        val status = when {
            current.written?.kind != EvidenceKind.EXACT -> RevisionStatus.UNCERTAIN
            previous?.status == FindingStatus.CONTRADICTED && current.status == FindingStatus.MATCHED ->
                RevisionStatus.RESOLVED
            previous?.written == null && current.status == FindingStatus.ADDITIONAL_TERM ->
                RevisionStatus.NEW_ADDITIONAL_TERM
            previous?.written?.value == current.written.value && previous?.status == current.status ->
                RevisionStatus.UNCHANGED
            else -> RevisionStatus.CHANGED
        }
        Revision(term, status, current)
    }
}

/** Teach-back records a separate review of the written term. */
fun checkUnderstanding(finding: Finding, enteredValue: String): Boolean? {
    val written = finding.written?.takeIf { it.kind == EvidenceKind.EXACT } ?: return null
    return normalizedValue(finding.category, enteredValue)?.let { it == written.value }
}

fun displayValue(term: Term, value: String?, hindi: Boolean): String {
    if (value == null) return if (hindi) "अभी स्पष्ट नहीं" else "Not established"
    if (term.unit != "INR") return when (value) {
        "required" -> if (hindi) "अनिवार्य" else "Required"
        "optional" -> if (hindi) "वैकल्पिक" else "Optional"
        else -> value
    }
    val strings = value.split('.')
    val integer = strings.first()
    val grouped = if (integer.length <= 3) integer else {
        val head = integer.dropLast(3).reversed().chunked(2).joinToString(",").reversed()
        "$head,${integer.takeLast(3)}"
    }
    return "₹$grouped" + strings.getOrNull(1)?.let { ".${it.padEnd(2, '0')}" }.orEmpty()
}

fun spokenValue(term: Term, value: String?, hindi: Boolean): String {
    if (value == null || term.unit != "INR") return displayValue(term, value, hindi)
    val amount = value.toBigDecimal()
    val whole = amount.toBigInteger()
    val paise = amount.remainder(BigDecimal.ONE).movePointRight(2).toInt()
    val wholeText = if (hindi) NumberFormat.getIntegerInstance(Locale.forLanguageTag("hi-IN"))
        .apply { isGroupingUsed = false }.format(whole) else englishIndianNumber(whole)
    return if (hindi) {
        "$wholeText रुपये" + if (paise == 0) "" else " और $paise पैसे"
    } else {
        "$wholeText rupees" + if (paise == 0) "" else " and ${englishIndianNumber(paise.toBigInteger())} paise"
    }
}

private fun englishIndianNumber(number: BigInteger): String {
    val scales = listOf(10_000_000L to "crore", 100_000L to "lakh", 1_000L to "thousand", 100L to "hundred")
    if (number < BigInteger.valueOf(100)) {
        val small = listOf("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
            "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen")
        val value = number.toInt()
        if (value < 20) return small[value]
        val tens = listOf("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
        return tens[value / 10 - 2] + if (value % 10 == 0) "" else "-${small[value % 10]}"
    }
    val (scale, label) = scales.first { number >= BigInteger.valueOf(it.first) }
    val (quotient, remainder) = number.divideAndRemainder(BigInteger.valueOf(scale))
    return "${englishIndianNumber(quotient)} $label" +
        if (remainder == BigInteger.ZERO) "" else " ${englishIndianNumber(remainder)}"
}
