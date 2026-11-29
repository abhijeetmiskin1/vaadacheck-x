package com.vaadacheck.x

import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognitionSupport
import android.speech.RecognitionSupportCallback
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import androidx.annotation.RequiresApi
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import java.util.Locale
import java.util.UUID

enum class Language(val flag: String, val locale: Locale) {
    ENGLISH("English", Locale.forLanguageTag("en-IN")),
    HINDI("हिन्दी", Locale.forLanguageTag("hi-IN"));

    fun text(english: String, hindi: String) = if (this == HINDI) hindi else english
}

enum class VoiceStatus { IDLE, CHECKING, LISTENING, TRANSCRIBING, NEEDS_REVIEW, SPEAKING, UNAVAILABLE, ERROR }

class LocalVoice(private val context: Context) {
    private val handler = Handler(Looper.getMainLooper())
    private var recognizer: SpeechRecognizer? = null
    private var activeUtterance: String? = null
    private var speechTimeout: Runnable? = null
    private var outputTimeout: Runnable? = null
    private var generation = 0
    private var closed = false

    var status by mutableStateOf(VoiceStatus.IDLE)
        private set
    var partial by mutableStateOf("")
        private set
    var ttsInitialized by mutableStateOf(false)
        private set

    private val tts = TextToSpeech(context) { result ->
        handler.post { if (!closed) ttsInitialized = result == TextToSpeech.SUCCESS }
    }

    fun canCheckSpeech(): Boolean =
        Build.VERSION.SDK_INT >= 33 && runCatching { SpeechRecognizer.isOnDeviceRecognitionAvailable(context) }
            .getOrDefault(false)

    fun listen(language: Language, acceptDraft: (String) -> Unit) {
        cancel()
        if (!canCheckSpeech()) {
            status = VoiceStatus.UNAVAILABLE
            return
        }
        val turn = generation
        val request = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, language.locale.toLanguageTag())
            putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
            putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
        }
        status = VoiceStatus.CHECKING
        val engine = runCatching { SpeechRecognizer.createOnDeviceSpeechRecognizer(context) }.getOrElse {
            status = VoiceStatus.UNAVAILABLE
            return
        }
        recognizer = engine
        engine.setRecognitionListener(object : RecognitionListener {
            override fun onReadyForSpeech(params: Bundle?) {
                if (turn == generation) status = VoiceStatus.LISTENING
            }

            override fun onEndOfSpeech() {
                if (turn == generation) status = VoiceStatus.TRANSCRIBING
            }

            override fun onResults(results: Bundle?) {
                if (turn != generation) return
                val text = firstResult(results)
                releaseCapture()
                if (text.isBlank()) status = VoiceStatus.ERROR else {
                    status = VoiceStatus.NEEDS_REVIEW
                    acceptDraft(text.take(2000))
                }
            }

            override fun onPartialResults(results: Bundle?) {
                if (turn == generation) partial = firstResult(results).take(2000)
            }

            override fun onError(error: Int) {
                if (turn != generation) return
                releaseCapture()
                status = VoiceStatus.ERROR
            }

            override fun onBeginningOfSpeech() = Unit
            override fun onRmsChanged(rmsdB: Float) = Unit
            override fun onBufferReceived(buffer: ByteArray?) = Unit
            override fun onEvent(eventType: Int, params: Bundle?) = Unit
        })
        speechTimeout = Runnable {
            if (turn == generation) {
                generation++
                releaseCapture()
                status = VoiceStatus.ERROR
            }
        }.also { handler.postDelayed(it, 22_000) }
        verifyInstalled(engine, request, language, turn)
    }

    @RequiresApi(33)
    private fun verifyInstalled(engine: SpeechRecognizer, request: Intent, language: Language, turn: Int) {
        val callback = object : RecognitionSupportCallback {
            override fun onSupportResult(support: RecognitionSupport) {
                if (turn != generation) return
                val localLanguage = support.installedOnDeviceLanguages.map(Locale::forLanguageTag)
                    .filter { it.language == language.locale.language }
                    .maxByOrNull { it.country == language.locale.country }
                if (localLanguage == null) {
                    releaseCapture()
                    status = VoiceStatus.UNAVAILABLE
                    return
                }
                request.putExtra(RecognizerIntent.EXTRA_LANGUAGE, localLanguage.toLanguageTag())
                runCatching { engine.startListening(request) }.onFailure { onError(0) }
            }

            override fun onError(error: Int) {
                if (turn != generation) return
                releaseCapture()
                status = VoiceStatus.UNAVAILABLE
            }
        }
        runCatching { engine.checkRecognitionSupport(request, context.mainExecutor, callback) }
            .onFailure { callback.onError(0) }
    }

    private fun firstResult(results: Bundle?): String =
        results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty()

    private fun releaseCapture() {
        speechTimeout?.let(handler::removeCallbacks)
        speechTimeout = null
        partial = ""
        recognizer?.destroy()
        recognizer = null
    }

    fun installedVoice(language: Language) = if (!ttsInitialized) null else runCatching {
        tts.voices.orEmpty().filter {
            it.locale.language == language.locale.language && !it.isNetworkConnectionRequired &&
                TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED !in it.features.orEmpty()
        }.maxWithOrNull(compareBy({ it.locale.country == language.locale.country }, { it.quality }))
    }.getOrNull()

    fun speak(text: String, language: Language) {
        cancel()
        val voice = installedVoice(language)
        if (voice == null || tts.setVoice(voice) != TextToSpeech.SUCCESS) {
            status = VoiceStatus.UNAVAILABLE
            return
        }
        val utterance = UUID.randomUUID().toString()
        activeUtterance = utterance
        status = VoiceStatus.CHECKING
        tts.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(id: String) = updateOutput(id, VoiceStatus.SPEAKING)
            override fun onDone(id: String) = updateOutput(id, VoiceStatus.IDLE)
            @Deprecated("Called by older voice services")
            override fun onError(id: String) = updateOutput(id, VoiceStatus.ERROR)
            override fun onError(id: String, errorCode: Int) = updateOutput(id, VoiceStatus.ERROR)
        })
        if (tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, utterance) != TextToSpeech.SUCCESS) {
            finishOutput(utterance, VoiceStatus.ERROR)
            return
        }
        outputTimeout = Runnable {
            if (activeUtterance == utterance) {
                tts.stop()
                finishOutput(utterance, VoiceStatus.ERROR)
            }
        }.also { handler.postDelayed(it, 18_000) }
    }

    private fun updateOutput(id: String, next: VoiceStatus) {
        handler.post {
            if (activeUtterance != id) return@post
            if (next == VoiceStatus.SPEAKING) status = next else finishOutput(id, next)
        }
    }

    private fun finishOutput(id: String, next: VoiceStatus) {
        if (activeUtterance != id) return
        activeUtterance = null
        outputTimeout?.let(handler::removeCallbacks)
        outputTimeout = null
        status = next
    }

    fun cancel() {
        generation++
        recognizer?.cancel()
        releaseCapture()
        activeUtterance = null
        outputTimeout?.let(handler::removeCallbacks)
        outputTimeout = null
        if (ttsInitialized) tts.stop()
        status = VoiceStatus.IDLE
    }

    fun close() {
        if (closed) return
        closed = true
        cancel()
        tts.shutdown()
    }
}
