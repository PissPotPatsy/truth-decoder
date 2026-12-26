/* Runs the coincidence test off the page. app.js starts it and stops it when you leave. */
importScripts("coincidence.js");
onmessage = (e) => {
  try { postMessage({ result: TDCoincidence.analyze(e.data) }); }
  catch (err) { postMessage({ error: err.message }); }
};
