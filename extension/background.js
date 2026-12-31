// Open the chat panel when the toolbar icon is clicked.
chrome.sidePanel
  .setPanelBehavior({ openPanelOnActionClick: true })
  .catch((error) => console.error("Couldn't set up the Jarvis panel:", error));

const RETRY_MS = 5000;
let server = null; // the connection to server.py; Chrome stops the server when it closes
let lastStart = 0;

function startServer() {
  if (server || Date.now() - lastStart < RETRY_MS) return;
  lastStart = Date.now();
  server = chrome.runtime.connectNative("com.jarvis.server");
  server.onDisconnect.addListener(() => {
    console.warn("Jarvis server stopped:", chrome.runtime.lastError?.message ?? "no reason given");
    server = null;
  });
}

// Having this listener is what makes Chrome run this file when it opens.
chrome.runtime.onStartup.addListener(startServer);
// The panel asks for this when it can't reach the server.
chrome.runtime.onMessage.addListener((message) => {
  if (message === "start-server") startServer();
});
startServer(); // also covers installing or reloading the extension
