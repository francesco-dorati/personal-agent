// Scan a book's barcode (its EAN-13 is the ISBN) with the camera, or read it from a photo, and
// put the number in the input with the given id; then press the button "<id>-go" (look it up).
// The scanner (ZXing, Apache-2.0, assets/vendor) loads only when first needed.
(function () {
  let reader = null, overlay = null;

  function lib() {
    return new Promise((ok, fail) => {
      if (window.ZXing) return ok(window.ZXing);
      const s = document.createElement("script");
      s.src = "/vendor/zxing.min.js";
      s.onload = () => ok(window.ZXing);
      s.onerror = () => fail(new Error("the scanner didn't load"));
      document.head.appendChild(s);
    });
  }

  function makeReader(Z) {
    const hints = new Map();
    hints.set(Z.DecodeHintType.POSSIBLE_FORMATS, [Z.BarcodeFormat.EAN_13, Z.BarcodeFormat.EAN_8, Z.BarcodeFormat.UPC_A]);
    hints.set(Z.DecodeHintType.TRY_HARDER, true);
    return new Z.BrowserMultiFormatReader(hints);
  }

  function put(id, text) {
    const el = document.getElementById(id);
    if (!el) return;
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
    setter.call(el, text);                                  // so React sees the change
    el.dispatchEvent(new Event("input", { bubbles: true }));
    const go = document.getElementById(id + "-go");
    if (go) setTimeout(() => go.click(), 80);
  }

  function close() {
    if (reader) { try { reader.reset(); } catch (e) { /* already stopped */ } reader = null; }
    if (overlay) { overlay.remove(); overlay = null; }
  }

  function show(message, withVideo) {
    close();
    overlay = document.createElement("div");
    overlay.className = "pa-scan";
    overlay.innerHTML = '<div class="pa-scan-box">' + (withVideo ? '<video playsinline muted></video><div class="pa-scan-line"></div>' : "")
      + "<p></p><button type=\"button\">Close</button></div>";
    overlay.querySelector("p").textContent = message;
    overlay.querySelector("button").onclick = close;
    overlay.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
    document.body.appendChild(overlay);
    return overlay;
  }

  window.paScan = async function (id) {
    const box = show("Hold the barcode on the back of the book up to the camera", true);
    try {
      const Z = await lib();
      reader = makeReader(Z);
      const result = await reader.decodeOnceFromVideoDevice(undefined, box.querySelector("video"));
      close();
      put(id, result.getText());
    } catch (e) {
      if (overlay === box) {
        const v = box.querySelector("video"), l = box.querySelector(".pa-scan-line");
        if (v) v.remove();
        if (l) l.remove();
        box.querySelector("p").textContent = "Couldn't use the camera (" + ((e && e.message) || e)
          + "). Type the ISBN instead, or use a photo of the barcode.";
      }
    }
  };

  window.paScanPhoto = function (id) {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = "image/*";
    input.onchange = async () => {
      const file = input.files && input.files[0];
      if (!file) return;
      const url = URL.createObjectURL(file);
      try {
        const Z = await lib();
        const result = await makeReader(Z).decodeFromImageUrl(url);
        put(id, result.getText());
      } catch (e) {
        show("No barcode found in that photo: try a sharper, closer one, or type the ISBN.", false);
      } finally {
        URL.revokeObjectURL(url);
      }
    };
    input.click();
  };
})();
