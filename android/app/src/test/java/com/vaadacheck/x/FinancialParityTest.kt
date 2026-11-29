package com.vaadacheck.x

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class FinancialParityTest {
    private val golden = JSONObject(File(checkNotNull(System.getProperty("parityFixture"))).readText())
    private val claims = golden.getJSONArray("reported").objects().associate {
        val term = category(it.getString("category"))
        term to Claim(term, it.getString("value"))
    }

    @Test
    fun originalAndRevisedReviewedTermsMatchGoldenStatusesAndSources() {
        for (version in listOf("v1", "v2")) {
            val expected = golden.getJSONObject("documents").getJSONObject(version).getJSONObject("findings")
            val written = written(version)
            val findings = compareTerms(claims, written).associateBy(Finding::category)
            assertEquals(expected.keySet(), findings.keys.map(Term::key).toSet())
            for ((term, finding) in findings) {
                val entry = expected.getJSONObject(term.key)
                assertEquals(entry.getString("status"), finding.status.name)
                assertEquals(entry.getString("document_value"), finding.written?.value)
                assertEquals(entry.getInt("page"), finding.written?.page)
                assertTrue(finding.written?.quote?.isNotBlank() == true)
            }
        }
    }

    @Test
    fun revisionMatchesGoldenWithoutRemovingMissingEvidence() {
        val original = written("v1")
        val revised = written("v2")
        val expected = golden.getJSONObject("revision")
        val revisions = compareRevisions(claims, original, revised)
        assertEquals(expected.keySet(), revisions.map { it.category.key }.toSet())
        for (revision in revisions) {
            val entry = expected.getJSONObject(revision.category.key)
            assertEquals(entry.getString("category"), revision.status.name)
            val conflict = if (entry.isNull("current_conflicted_with_promise")) null
                else entry.getBoolean("current_conflicted_with_promise")
            assertEquals(conflict, revision.current.conflictedWithPromise)
        }
        val missing = compareRevisions(claims, original, revised - Term.INSURANCE).first { it.category == Term.INSURANCE }
        assertEquals(RevisionStatus.UNCERTAIN, missing.status)
    }

    @Test
    fun humanReviewedConditionalAndAmbiguousTermsRemainDistinctAndScoped() {
        val controls = golden.getJSONArray("clause_controls").objects()
        val versions = listOf(EvidenceKind.CONDITIONAL, EvidenceKind.AMBIGUOUS, EvidenceKind.AMBIGUOUS)
        for ((index, entry) in controls.withIndex()) {
            val term = category(entry.getString("category"))
            val evidence = versions.getOrNull(index)?.let { kind ->
                val value = if (entry.isNull("document_value")) null else entry.getString("document_value")
                mapOf(term to WrittenTerm(term, value, kind, "agreement", 1, entry.getString("clause")))
            }.orEmpty()
            val finding = compareTerms(claims, evidence).first { it.category == term }
            assertEquals(entry.getString("status"), finding.status.name)
        }
        val ambiguousTranscript = golden.getJSONObject("ambiguous_capture").getString("transcript")
        assertNull(normalizedValue(Term.PROCESSING_FEE, ambiguousTranscript))
        val case = LocalCase(label = "Fictional sample", claims = claims)
        val revised = case.copy(note = ambiguousTranscript).withClaim(Term.PROCESSING_FEE, "100")
        val before = claims.getValue(Term.PROCESSING_FEE)
        val after = revised.claims.getValue(Term.PROCESSING_FEE)
        assertEquals(case.claims[Term.PRINCIPAL], revised.claims[Term.PRINCIPAL])
        assertEquals(before.id, after.id)
        assertEquals(before.revision + 1, after.revision)
    }

    @Test
    fun numericTeachBackDoesNotResolveAFinding() {
        val processingFee = compareTerms(claims, written("v1")).first { it.category == Term.PROCESSING_FEE }
        val expected = golden.getJSONArray("teach_back")
        listOf("0", "3000").forEachIndexed { index, input ->
            assertEquals(expected.getJSONObject(index).getString("status") == "UNDERSTOOD",
                checkUnderstanding(processingFee, input))
            assertFalse(expected.getJSONObject(index).getBoolean("finding_resolved"))
            assertEquals(FindingStatus.CONTRADICTED, processingFee.status)
        }
        assertNull(checkUnderstanding(processingFee, expected.getJSONObject(2).getString("answer")))
    }

    @Test
    fun indianCurrencyEntryAndEnglishPronunciationPreserveExactAmounts() {
        assertEquals("100000.5", normalizedAmount("₹१,००,०००.५०"))
        assertEquals("100000.50", displayValue(Term.PRINCIPAL, "100000.5", false)
            .replace("₹", "").replace(",", ""))
        assertEquals("one lakh rupees and fifty paise", spokenValue(Term.PRINCIPAL, "100000.5", false))
        assertNull(normalizedAmount("1,00,00"))
        assertNull(normalizedAmount("approximately 3000"))
        assertNull(normalizedAmount("-3000"))
    }

    private fun written(version: String): Map<Term, WrittenTerm> {
        val document = golden.getJSONObject("documents").getJSONObject(version)
        val findings = document.getJSONObject("findings")
        val pages = document.getJSONArray("pages")
        return findings.keySet().associate { key ->
            val expected = findings.getJSONObject(key)
            val term = category(key)
            val page = expected.getInt("page")
            term to WrittenTerm(term, expected.getString("document_value"), EvidenceKind.EXACT,
                document.getString("file"), page, pages.getString(page - 1))
        }
    }

    private fun category(key: String) = Term.entries.first { it.key == key }
    private fun JSONArray.objects() = List(length(), ::getJSONObject)
}
