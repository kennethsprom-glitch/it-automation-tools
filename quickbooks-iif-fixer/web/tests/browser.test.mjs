import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import assert from "node:assert/strict";
import { test, before, after } from "node:test";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright";
import {
  assertSameBytes,
  htmlPath,
  runCli,
  runOracle,
  samplesDir,
} from "./helpers.mjs";

const sampleExport = path.join(samplesDir, "sample_export.iif");
const sampleNet45 = path.join(samplesDir, "sample_net45.iif");
const sampleCp1252 = path.join(samplesDir, "sample_cp1252.iif");
const pageUrl = pathToFileURL(htmlPath).href;

/*
Save dialog acceptance

Download calls window.showSaveFilePicker, with window as this, in the click
turn when that property is a function.
- suggestedName is the original file name with _IMPORT-READY before the
  extension (invoices.iif -> invoices_IMPORT-READY.iif). No slash in the name.
- types offers a MIME type and an extension of .iif (starts with a dot, no
  trailing dot, 16 characters or fewer).
- the chosen file is written with the same bytes as today's anchor download:
  one octet-stream Blob, no string encoding, CRLF unchanged.
Cancel: AbortError, thrown or rejected, does not download, does not show
#error, and leaves the preview and the Download button usable.
Unavailable: if showSaveFilePicker is missing or not a function, the anchor
download is unchanged, including its file name.
SecurityError or NotAllowedError, from the picker or from the write, uses
that same anchor download and does not show #error. A failed write aborts
the writable first, including when write() throws before returning a promise.
A TypeError from the picker (a file name or option the dialog rejects) uses
the anchor download. Any other failure shows #error, does not download, and
does not put file contents in the message.
The options passed to the real Chromium picker must be accepted (the headless
result is a cancel or a block, not a TypeError).
A second click while the dialog is still open does not start another save.
After the dialog finishes, Download works again.
*/

let browser;

before(async () => {
  browser = await chromium.launch({
    headless: true,
    args: ["--no-sandbox", "--disable-dev-shm-usage"],
  });
});

after(async () => {
  if (browser) await browser.close();
});

async function openPage() {
  const context = await browser.newContext({ acceptDownloads: true, offline: true });
  const page = await context.newPage();
  const requests = [];
  page.on("request", (request) => requests.push(request.url()));
  await page.goto(pageUrl);
  return { context, page, requests };
}

async function withoutSavePicker(page) {
  await page.evaluate(() => {
    delete window.showSaveFilePicker;
    window.showSaveFilePicker = undefined;
  });
}

async function captureDownload(page) {
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.click("#download"),
  ]);
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "iif-dl-"));
  const target = path.join(dir, download.suggestedFilename());
  await download.saveAs(target);
  const bytes = fs.readFileSync(target);
  fs.rmSync(dir, { recursive: true, force: true });
  return { bytes, filename: download.suggestedFilename() };
}

async function downloadBytes(page) {
  await withoutSavePicker(page);
  return captureDownload(page);
}

function cp1252ReadyBytes() {
  return runOracle(sampleCp1252, { terms: "Net 30" }, "cp1252").bytes;
}

async function dropFile(page, filePath, filename) {
  const payload = fs.readFileSync(filePath).toString("base64");
  await page.evaluate(({ b64, filename: name }) => {
    const binary = atob(b64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    const file = new File([bytes], name);
    const transfer = new DataTransfer();
    transfer.items.add(file);
    const drop = document.getElementById("drop");
    drop.dispatchEvent(new DragEvent("drop", { dataTransfer: transfer, bubbles: true, cancelable: true }));
  }, { b64: payload, filename });
  await page.waitForSelector("#preview .invoice");
}

function acceptedExtensions(types) {
  const found = [];
  for (const type of types || []) {
    for (const exts of Object.values(type.accept || {})) {
      for (const ext of exts) found.push(ext);
    }
  }
  return found;
}

function assertIifType(types) {
  assert.ok(Array.isArray(types) && types.length > 0);
  for (const type of types) {
    for (const [mime, exts] of Object.entries(type.accept || {})) {
      assert.match(mime, /^[A-Za-z0-9!#$&^_.+-]+\/[A-Za-z0-9!#$&^_.+-]+$/);
      assert.ok(Array.isArray(exts) && exts.length > 0);
      for (const ext of exts) {
        assert.match(ext, /^\.[A-Za-z0-9]+$/);
        assert.ok(ext.length <= 16);
      }
    }
  }
  assert.ok(acceptedExtensions(types).includes(".iif"));
}

async function noDownload(page, action) {
  const leaked = page.waitForEvent("download", { timeout: 1000 }).then(() => true, () => false);
  await action();
  assert.equal(await leaked, false);
}

async function writtenBytes(page) {
  const b64 = await page.evaluate(async () => {
    const parts = window.__written || [];
    const chunks = [];
    for (const part of parts) {
      const data = part && part.type === "write" && Object.prototype.hasOwnProperty.call(part, "data") ? part.data : part;
      if (typeof data === "string") {
        chunks.push(new TextEncoder().encode(data));
      } else if (data instanceof Blob) {
        chunks.push(new Uint8Array(await data.arrayBuffer()));
      } else if (data && data.buffer) {
        chunks.push(new Uint8Array(data.buffer, data.byteOffset || 0, data.byteLength));
      } else {
        throw new Error("unexpected write payload");
      }
    }
    let len = 0;
    for (const chunk of chunks) len += chunk.length;
    const out = new Uint8Array(len);
    let offset = 0;
    for (const chunk of chunks) {
      out.set(chunk, offset);
      offset += chunk.length;
    }
    let binary = "";
    const stride = 0x8000;
    for (let i = 0; i < out.length; i += stride) {
      binary += String.fromCharCode.apply(null, out.subarray(i, i + stride));
    }
    return btoa(binary);
  });
  return Buffer.from(b64, "base64");
}

async function noHorizontalOverflow(page) {
  return page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1);
}

test("file:// page loads a fake sample and the download matches Python", { timeout: 120000 }, async () => {
  const before = fs.readFileSync(sampleNet45);
  const { context, page, requests } = await openPage();
  try {
    assert.equal(await page.title(), "Trinium to GSL IIF Fix (Web)");
    assert.match(await page.locator("header").innerText(), /Files are processed only in your browser\./);
    await page.setInputFiles("#file", sampleNet45);
    await page.waitForSelector("#preview .invoice");
    const preview = await page.locator("#preview").innerText();
    assert.match(preview, /Invoice 9001/);
    assert.match(preview, /ACME HARBOR SAMPLE/);
    assert.match(preview, /Net 45/);
    assert.match(preview, /Net 30/);
    assert.match(preview, /12\/13\/2026/);
    assert.match(preview, /11\/28\/2026/);
    assert.match(preview, /01\/29\/2027/);
    assert.match(preview, /01\/14\/2027/);
    assert.match(preview, /Drayage/);
    assert.match(preview, /Fuel Surcharge/);
    assert.match(preview, /PRE PULL/);
    assert.match(preview, /PER DIEM/);
    assert.match(preview, /Chassis Rental/);
    for (const code of ["DR", "FSC", "PRE", "PD", "CHR"]) assert.match(preview, new RegExp(`\\b${code}\\b`));
    assert.match(preview, /before/i);
    assert.match(preview, /after/i);

    await page.setViewportSize({ width: 390, height: 844 });
    assert.equal(await noHorizontalOverflow(page), true);
    await page.setViewportSize({ width: 1280, height: 800 });
    assert.equal(await noHorizontalOverflow(page), true);

    const saved = await downloadBytes(page);
    assert.equal(saved.filename, "sample_net45_IMPORT-READY.iif");
    const cli = runCli(sampleNet45);
    assertSameBytes(saved.bytes, cli.bytes, "browser default download");
    assert.deepEqual(fs.readFileSync(sampleNet45), before);
    assert.equal(requests.some((url) => url.startsWith("http:") || url.startsWith("https:")), false);
  } finally {
    await context.close();
  }
});

test("file:// custom terms and closed-period downloads match Python", { timeout: 120000 }, async () => {
  const { context, page } = await openPage();
  try {
    await page.setInputFiles("#file", sampleNet45);
    await page.waitForSelector("#preview .invoice");
    await page.fill("#terms", "Net 15");
    await page.waitForFunction(() => document.body.innerText.includes("11/13/2026"));
    let saved = await downloadBytes(page);
    assert.equal(saved.filename, "sample_net45_IMPORT-READY.iif");
    assertSameBytes(saved.bytes, runCli(sampleNet45, ["--terms", "Net 15"]).bytes, "browser Net 15");

    await page.fill("#terms", "Due on receipt");
    await page.waitForSelector("#warnings");
    assert.match(await page.locator("#warnings").innerText(), /does not name a number of days/);
    saved = await downloadBytes(page);
    assertSameBytes(saved.bytes, runCli(sampleNet45, ["--terms", "Due on receipt"]).bytes, "browser due on receipt");

    await page.setInputFiles("#file", sampleExport);
    await page.fill("#terms", "Net 30");
    await page.fill("#date", "03/02/2026");
    await page.fill("#termsDays", "30");
    await page.waitForSelector("#preview .flag");
    assert.equal(await page.locator("#preview .flag").count(), 1);
    assert.match(await page.locator("#preview").innerText(), /01\/05\/2026/);
    assert.match(await page.locator("#preview").innerText(), /03\/02\/2026/);
    saved = await downloadBytes(page);
    assert.equal(saved.filename, "sample_export_IMPORT-READY.iif");
    assertSameBytes(
      saved.bytes,
      runCli(sampleExport, ["--date", "03/02/2026", "--terms-days", "30", "--terms", "Net 30"]).bytes,
      "browser closed period",
    );

    await page.fill("#date", "01/01/2026");
    await page.waitForFunction(() => !document.querySelector("#preview .flag"));
    saved = await downloadBytes(page);
    assertSameBytes(
      saved.bytes,
      runCli(sampleExport, ["--date", "01/01/2026", "--terms-days", "30"]).bytes,
      "browser rewrites dates that are not before the new date",
    );
    assert.equal(await page.locator("#preview .flag").count(), 0);

    await page.setInputFiles("#file", sampleNet45);
    await page.fill("#date", "11/01/2026");
    await page.fill("#termsDays", "30");
    await page.waitForSelector("#preview .flag");
    assert.equal(await page.locator("#preview .flag").count(), 1);
    saved = await downloadBytes(page);
    assertSameBytes(
      saved.bytes,
      runCli(sampleNet45, ["--date", "11/01/2026", "--terms-days", "30", "--terms", "Net 30"]).bytes,
      "browser flags only the earlier invoice and still rewrites every date",
    );
  } finally {
    await context.close();
  }
});

test("file:// drag and drop loads the sample", { timeout: 120000 }, async () => {
  const { context, page } = await openPage();
  try {
    const payload = fs.readFileSync(sampleExport).toString("base64");
    await page.evaluate((b64) => {
      const binary = atob(b64);
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
      const file = new File([bytes], "sample_export.iif");
      const transfer = new DataTransfer();
      transfer.items.add(file);
      const drop = document.getElementById("drop");
      drop.dispatchEvent(new DragEvent("drop", { dataTransfer: transfer, bubbles: true, cancelable: true }));
    }, payload);
    await page.waitForSelector("#preview .invoice");
    const saved = await downloadBytes(page);
    assert.equal(saved.filename, "sample_export_IMPORT-READY.iif");
    assertSameBytes(saved.bytes, runCli(sampleExport).bytes, "drag and drop download");
  } finally {
    await context.close();
  }
});

test("save dialog suggests the import-ready name and writes the same bytes", { timeout: 120000 }, async () => {
  const { context, page } = await openPage();
  const leaked = page.waitForEvent("download", { timeout: 1000 }).then(() => true, () => false);
  try {
    await dropFile(page, sampleCp1252, "invoices.iif");
    await page.evaluate(() => {
      window.__pickerCalls = [];
      window.__written = [];
      window.__pickerClosed = false;
      window.showSaveFilePicker = function (options) {
        window.__pickerCalls.push({
          suggestedName: options && options.suggestedName,
          id: options && options.id,
          types: options && options.types ? JSON.parse(JSON.stringify(options.types)) : null,
          thisIsWindow: this === window,
        });
        return Promise.resolve({
          createWritable: () => Promise.resolve({
            write: (data) => {
              window.__written.push(data);
              return Promise.resolve();
            },
            close: () => {
              window.__pickerClosed = true;
              return Promise.resolve();
            },
            abort: () => Promise.resolve(),
          }),
        });
      };
    });
    await page.click("#download");
    await page.waitForFunction(() => window.__pickerClosed === true);
    const call = await page.evaluate(() => window.__pickerCalls[0]);
    assert.equal(call.suggestedName, "invoices_IMPORT-READY.iif");
    assert.equal(call.thisIsWindow, true);
    assert.equal(String(call.suggestedName).includes("/"), false);
    assert.equal(String(call.suggestedName).includes("\\"), false);
    assertIifType(call.types);
    assert.ok(acceptedExtensions(call.types).includes(".IIF"));
    assert.equal(call.id, undefined);
    assertSameBytes(await writtenBytes(page), cp1252ReadyBytes(), "picker write");
    assert.equal(await leaked, false);
    assert.equal(await page.locator("#error").isHidden(), true);
    assert.ok(await page.locator("#preview .invoice").count() > 0);
  } finally {
    await leaked;
    await context.close();
  }
});

test("cancelling the save dialog does nothing", { timeout: 120000 }, async () => {
  const { context, page } = await openPage();
  try {
    await page.setInputFiles("#file", sampleNet45);
    await page.waitForSelector("#preview .invoice");
    await page.evaluate(() => {
      window.__pickerCalls = 0;
      window.showSaveFilePicker = () => {
        window.__pickerCalls += 1;
        return Promise.reject(new DOMException("The user aborted a request.", "AbortError"));
      };
    });
    await noDownload(page, async () => {
      await page.click("#download");
      await page.waitForFunction(() => window.__pickerCalls >= 1);
    });
    assert.equal(await page.locator("#error").isHidden(), true);
    assert.ok(await page.locator("#preview .invoice").count() > 0);
    assert.equal(await page.locator("#download").isEnabled(), true);

    await page.evaluate(() => {
      window.showSaveFilePicker = () => {
        window.__pickerCalls += 1;
        throw new DOMException("The user aborted a request.", "AbortError");
      };
    });
    await noDownload(page, async () => {
      await page.click("#download");
      await page.waitForFunction(() => window.__pickerCalls >= 2);
    });
    assert.equal(await page.locator("#error").isHidden(), true);
    assert.equal(await page.locator("#download").isEnabled(), true);
  } finally {
    await context.close();
  }
});

test("without showSaveFilePicker the download keeps the import-ready name and bytes", { timeout: 120000 }, async () => {
  const { context, page } = await openPage();
  try {
    await dropFile(page, sampleCp1252, "invoices.iif");
    await withoutSavePicker(page);
    const saved = await captureDownload(page);
    assert.equal(await page.evaluate(() => typeof window.showSaveFilePicker), "undefined");
    assert.equal(saved.filename, "invoices_IMPORT-READY.iif");
    assertSameBytes(saved.bytes, cp1252ReadyBytes(), "fallback download");
    assert.equal(await page.locator("#error").isHidden(), true);
  } finally {
    await context.close();
  }
});

test("a SecurityError from the save dialog falls back to the download", { timeout: 120000 }, async () => {
  const { context, page } = await openPage();
  try {
    await dropFile(page, sampleCp1252, "invoices.iif");
    await page.evaluate(() => {
      window.__pickerCalls = 0;
      window.showSaveFilePicker = function () {
        window.__pickerCalls += 1;
        throw new DOMException("Cross origin sub frames aren't allowed to show a file picker.", "SecurityError");
      };
    });
    let saved = await captureDownload(page);
    assert.equal(await page.evaluate(() => window.__pickerCalls), 1);
    assert.equal(saved.filename, "invoices_IMPORT-READY.iif");
    assertSameBytes(saved.bytes, cp1252ReadyBytes(), "sync SecurityError fallback");
    assert.equal(await page.locator("#error").isHidden(), true);

    await page.evaluate(() => {
      window.showSaveFilePicker = function () {
        window.__pickerCalls += 1;
        return Promise.reject(new DOMException("blocked", "SecurityError"));
      };
    });
    saved = await captureDownload(page);
    assert.equal(await page.evaluate(() => window.__pickerCalls), 2);
    assert.equal(saved.filename, "invoices_IMPORT-READY.iif");
    assertSameBytes(saved.bytes, cp1252ReadyBytes(), "rejected SecurityError fallback");
    assert.equal(await page.locator("#error").isHidden(), true);
  } finally {
    await context.close();
  }
});

test("a save failure other than cancel or a blocked picker does not download", { timeout: 120000 }, async () => {
  const { context, page } = await openPage();
  try {
    await page.setInputFiles("#file", sampleNet45);
    await page.waitForSelector("#preview .invoice");
    await page.evaluate(() => {
      window.__pickerCalls = 0;
      window.__aborted = false;
      window.showSaveFilePicker = () => {
        window.__pickerCalls += 1;
        return Promise.resolve({
          createWritable: () => Promise.resolve({
            write: () => Promise.reject(new Error("disk full")),
            close: () => Promise.resolve(),
            abort: () => {
              window.__aborted = true;
              return Promise.resolve();
            },
          }),
        });
      };
    });
    await noDownload(page, async () => {
      await page.click("#download");
      await page.waitForFunction(() => window.__aborted === true);
    });
    assert.equal(await page.locator("#error").isHidden(), false);
    const message = await page.locator("#error").innerText();
    assert.match(message, /could not be saved/i);
    assert.doesNotMatch(message, /ACME|9001|SAMPLE-CONT/);
    assert.ok(await page.locator("#preview .invoice").count() > 0);
    assert.equal(await page.locator("#download").isEnabled(), true);

    await page.evaluate(() => {
      window.__aborted = false;
      window.showSaveFilePicker = () => {
        window.__pickerCalls += 1;
        return Promise.resolve({
          createWritable: () => Promise.resolve({
            write: () => {
              throw new Error("sync write failed");
            },
            close: () => Promise.resolve(),
            abort: () => {
              window.__aborted = true;
              return Promise.resolve();
            },
          }),
        });
      };
    });
    await noDownload(page, async () => {
      await page.click("#download");
      await page.waitForFunction(() => window.__aborted === true);
    });
    const syncMessage = await page.locator("#error").innerText();
    assert.match(syncMessage, /could not be saved/i);
    assert.doesNotMatch(syncMessage, /ACME|9001|SAMPLE-CONT/);
  } finally {
    await context.close();
  }
});

test("a blocked save dialog or a blocked write still downloads the same bytes", { timeout: 120000 }, async () => {
  const { context, page } = await openPage();
  try {
    await dropFile(page, sampleCp1252, "invoices.iif");
    const install = async (mode) => {
      await page.evaluate((modeName) => {
        window.__pickerCalls = window.__pickerCalls || 0;
        window.__aborted = false;
        window.showSaveFilePicker = function () {
          window.__pickerCalls += 1;
          if (modeName === "not-allowed-sync") {
            throw new DOMException("The request is not allowed by the user agent or the platform in the current context.", "NotAllowedError");
          }
          if (modeName === "not-allowed-reject") {
            return Promise.reject(new DOMException("blocked", "NotAllowedError"));
          }
          if (modeName === "type-error") {
            throw new TypeError("Failed to execute 'showSaveFilePicker' on 'Window': Name is not allowed.");
          }
          return Promise.resolve({
            createWritable: () => Promise.resolve({
              write: () => Promise.reject(new DOMException("The request is not allowed by the user agent or the platform in the current context.", "NotAllowedError")),
              close: () => Promise.resolve(),
              abort: () => {
                window.__aborted = true;
                return Promise.resolve();
              },
            }),
          });
        };
      }, mode);
    };
    for (const mode of ["not-allowed-sync", "not-allowed-reject", "type-error"]) {
      await install(mode);
      const before = await page.evaluate(() => window.__pickerCalls);
      const saved = await captureDownload(page);
      assert.equal(await page.evaluate(() => window.__pickerCalls), before + 1);
      assert.equal(saved.filename, "invoices_IMPORT-READY.iif");
      assertSameBytes(saved.bytes, cp1252ReadyBytes(), mode);
      assert.equal(await page.locator("#error").isHidden(), true);
    }
    await install("write-blocked");
    const saved = await captureDownload(page);
    assert.equal(await page.evaluate(() => window.__aborted), true);
    assert.equal(saved.filename, "invoices_IMPORT-READY.iif");
    assertSameBytes(saved.bytes, cp1252ReadyBytes(), "blocked write");
    assert.equal(await page.locator("#error").isHidden(), true);
  } finally {
    await context.close();
  }
});

test("a second click does not open another save while the dialog is open", { timeout: 120000 }, async () => {
  const { context, page } = await openPage();
  try {
    await page.setInputFiles("#file", sampleNet45);
    await page.waitForSelector("#preview .invoice");
    await page.evaluate(() => {
      window.__pickerCalls = 0;
      window.__release = null;
      window.showSaveFilePicker = () => {
        window.__pickerCalls += 1;
        return new Promise((resolve) => {
          window.__release = resolve;
        });
      };
    });
    await noDownload(page, async () => {
      await page.click("#download");
      await page.waitForFunction(() => window.__pickerCalls === 1);
      await page.click("#download");
      await page.evaluate(() => new Promise((resolve) => setTimeout(resolve, 0)));
    });
    assert.equal(await page.evaluate(() => window.__pickerCalls), 1);
    await page.evaluate(() => {
      window.showSaveFilePicker = function (options) {
        window.__pickerCalls += 1;
        window.__suggested = options && options.suggestedName;
        return Promise.resolve({
          createWritable: () => Promise.resolve({
            write: (data) => {
              window.__written = [data];
              return Promise.resolve();
            },
            close: () => {
              window.__pickerClosed = true;
              return Promise.resolve();
            },
            abort: () => Promise.resolve(),
          }),
        });
      };
      const release = window.__release;
      window.__release = null;
      release({
        createWritable: () => Promise.resolve({
          write: () => Promise.resolve(),
          close: () => Promise.resolve(),
          abort: () => Promise.resolve(),
        }),
      });
    });
    await page.waitForFunction(() => window.__pickerCalls === 1);
    const again = page.waitForEvent("download", { timeout: 1000 }).then(() => true, () => false);
    await page.click("#download");
    await page.waitForFunction(() => window.__pickerClosed === true);
    assert.equal(await page.evaluate(() => window.__pickerCalls), 2);
    assert.equal(await page.evaluate(() => window.__suggested), "sample_net45_IMPORT-READY.iif");
    assert.equal(await again, false);
    assert.equal(await page.locator("#error").isHidden(), true);
  } finally {
    await context.close();
  }
});

test("Chromium accepts the save dialog options", { timeout: 120000 }, async () => {
  const { context, page } = await openPage();
  try {
    await page.setInputFiles("#file", sampleNet45);
    await page.waitForSelector("#preview .invoice");
    const wrapped = await page.evaluate(() => {
      const native = window.showSaveFilePicker;
      if (typeof native !== "function") return false;
      window.__nativeResult = null;
      window.__nativeOptions = null;
      window.showSaveFilePicker = function (options) {
        window.__nativeOptions = {
          suggestedName: options && options.suggestedName,
          id: options && options.id,
          types: options && options.types ? JSON.parse(JSON.stringify(options.types)) : null,
        };
        try {
          const pending = native.call(this, options);
          return Promise.resolve(pending).then((handle) => {
            window.__nativeResult = "opened";
            return handle;
          }, (err) => {
            window.__nativeResult = err && err.name ? err.name : "rejected";
            throw err;
          });
        } catch (err) {
          window.__nativeResult = "threw:" + (err && err.name ? err.name : "Error");
          throw err;
        }
      };
      return true;
    });
    assert.equal(wrapped, true);
    await noDownload(page, async () => {
      await page.click("#download");
      await page.waitForFunction(() => window.__nativeResult != null);
    });
    const result = await page.evaluate(() => window.__nativeResult);
    assert.notEqual(result, "TypeError");
    assert.notEqual(result, "threw:TypeError");
    assert.ok(result === "AbortError" || result === "SecurityError" || result === "NotAllowedError" || result === "threw:SecurityError" || result === "threw:NotAllowedError");
    const options = await page.evaluate(() => window.__nativeOptions);
    assert.equal(options.suggestedName, "sample_net45_IMPORT-READY.iif");
    assert.equal(options.id, undefined);
    assertIifType(options.types);
    assert.ok(acceptedExtensions(options.types).includes(".IIF"));
    assert.equal(await page.locator("#error").isHidden(), true);
  } finally {
    await context.close();
  }
});
