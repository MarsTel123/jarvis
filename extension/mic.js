// Chrome can't ask for the microphone from a side panel, so the panel opens this page in a tab to ask.
navigator.mediaDevices.getUserMedia({ audio: true }).then(
  (stream) => {
    stream.getTracks().forEach((track) => track.stop());
    document.getElementById("text").textContent = "Done. You can close this tab and talk to Jarvis.";
  },
  (error) => {
    document.getElementById("text").textContent =
      `Jarvis can't use the microphone (${error.message}). Allow it from the icon beside the address bar, and allow ` +
      "Chrome in System Settings > Privacy & Security > Microphone. Then reload this page.";
  },
);
