/* Web Speech API — voice input for the assistant (progressive enhancement). */
(function () {
  "use strict";

  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const mic = document.querySelector("[data-mic]");
  const status = document.querySelector("[data-voice-status]");

  if (!mic) return;

  if (!Recognition) {
    mic.addEventListener("click", () => {
      if (status) status.textContent = "Voice input is not supported in this browser. Please type instead.";
    });
    return;
  }

  const recognition = new Recognition();
  recognition.continuous = false;
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;
  let listening = false;

  function languageTag() {
    const code = (window.SSChat && window.SSChat.getLanguage && window.SSChat.getLanguage()) || "en";
    return { ta: "ta-IN", hi: "hi-IN", en: "en-IN" }[code] || "en-IN";
  }

  function setListening(value) {
    listening = value;
    mic.classList.toggle("listening", value);
    mic.setAttribute("aria-pressed", value ? "true" : "false");
    if (status) {
      status.textContent = value ? "Listening… speak now." : "";
    }
  }

  mic.addEventListener("click", () => {
    if (listening) {
      recognition.stop();
      return;
    }
    try {
      recognition.lang = languageTag();
      recognition.start();
      setListening(true);
    } catch (error) {
      setListening(false);
      if (status) status.textContent = "Microphone could not start. Check browser permissions.";
    }
  });

  recognition.addEventListener("result", (event) => {
    const transcript = Array.from(event.results)
      .map((result) => result[0] && result[0].transcript)
      .join(" ")
      .trim();
    setListening(false);
    if (!transcript) return;
    const input = document.querySelector("[data-chat-input]");
    if (input) input.value = transcript;
    if (window.SSChat && window.SSChat.submit) window.SSChat.submit(transcript);
  });

  recognition.addEventListener("error", (event) => {
    setListening(false);
    if (!status) return;
    const messages = {
      "not-allowed": "Microphone permission was denied.",
      "service-not-allowed": "Speech recognition is blocked by the browser.",
      "no-speech": "I did not catch that. Please try again.",
      network: "Speech recognition needs a network connection.",
    };
    status.textContent = messages[event.error] || "Voice input stopped. Please try again.";
  });

  recognition.addEventListener("end", () => setListening(false));
})();
