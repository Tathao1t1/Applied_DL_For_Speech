#!/usr/bin/env node
// Researcher-side key management for encrypted consent records. No dependencies (Node >= 20).
//
//   node scripts/consent-keys.mjs generate <out-dir>
//       Writes consent_public_key.txt (goes into VITE_CONSENT_PUBLIC_KEY at build time) and
//       consent_private_key.pem (keep offline; share only with the named researchers).
//
//   node scripts/consent-keys.mjs decrypt <private-key.pem> <CONSENT-dir> <out-dir>
//       Decrypts every CONSENT/<speaker>/<id>.json into <out-dir>: one folder per record with
//       record.json and signature PNGs, plus master_key.csv linking speaker codes to names.
//       The output is identifying information: keep it encrypted and delete it by 31 Dec 2026.

import { webcrypto as crypto } from "node:crypto";
import { mkdir, readFile, readdir, writeFile } from "node:fs/promises";
import { join } from "node:path";

const subtle = crypto.subtle;
const fromBase64 = (value) => new Uint8Array(Buffer.from(value, "base64"));

async function generate(outDir) {
  const pair = await subtle.generateKey(
    { name: "RSA-OAEP", modulusLength: 3072, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" },
    true,
    ["wrapKey", "unwrapKey"]
  );
  const spki = Buffer.from(await subtle.exportKey("spki", pair.publicKey)).toString("base64");
  const pkcs8 = Buffer.from(await subtle.exportKey("pkcs8", pair.privateKey)).toString("base64");
  const pem = `-----BEGIN PRIVATE KEY-----\n${pkcs8.match(/.{1,64}/g).join("\n")}\n-----END PRIVATE KEY-----\n`;
  await mkdir(outDir, { recursive: true });
  await writeFile(join(outDir, "consent_public_key.txt"), `${spki}\n`);
  await writeFile(join(outDir, "consent_private_key.pem"), pem, { mode: 0o600 });
  const keyId = Buffer.from(await subtle.digest("SHA-256", fromBase64(spki))).subarray(0, 8).toString("hex");
  console.log(`Key pair written to ${outDir} (key_id ${keyId}).`);
  console.log("Never commit consent_private_key.pem or upload it to the server.");
}

async function* jsonFiles(dir) {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) yield* jsonFiles(path);
    else if (entry.name.endsWith(".json")) yield path;
  }
}

const csvCell = (value) => `"${String(value ?? "").replaceAll('"', '""')}"`;

async function decrypt(keyPath, consentDir, outDir) {
  const pem = await readFile(keyPath, "utf8");
  const der = fromBase64(pem.replace(/-----(BEGIN|END) PRIVATE KEY-----|\s+/g, ""));
  const privateKey = await subtle.importKey("pkcs8", der, { name: "RSA-OAEP", hash: "SHA-256" }, false, ["unwrapKey"]);
  const rows = [["speaker_id", "consent_id", "pathway", "form", "signer_role", "signer_name", "participant_name", "signed_at"]];
  let count = 0;
  for await (const path of jsonFiles(consentDir)) {
    const stored = JSON.parse(await readFile(path, "utf8"));
    const { envelope } = stored;
    const aesKey = await subtle.unwrapKey("raw", fromBase64(envelope.wrapped_key), privateKey, { name: "RSA-OAEP" }, { name: "AES-GCM" }, false, ["decrypt"]);
    const plaintext = await subtle.decrypt({ name: "AES-GCM", iv: fromBase64(envelope.iv) }, aesKey, fromBase64(envelope.ciphertext));
    const record = JSON.parse(new TextDecoder().decode(plaintext));
    if (record.speaker_id !== stored.speaker_id) throw new Error(`${path}: speaker_id mismatch`);
    const recordDir = join(outDir, stored.speaker_id, stored.consent_id);
    await mkdir(recordDir, { recursive: true, mode: 0o700 });
    for (const signature of record.signatures) {
      const png = signature.signature_png.replace(/^data:image\/png;base64,/, "");
      await writeFile(join(recordDir, `${signature.form}_signature.png`), Buffer.from(png, "base64"), { mode: 0o600 });
      rows.push([stored.speaker_id, stored.consent_id, record.pathway, signature.form, signature.signer_role, signature.signer_name, signature.participant_name, signature.signed_at]);
    }
    await writeFile(join(recordDir, "record.json"), JSON.stringify({ ...stored, decrypted: record }, null, 2), { mode: 0o600 });
    count += 1;
  }
  await mkdir(outDir, { recursive: true, mode: 0o700 });
  await writeFile(join(outDir, "master_key.csv"), `${rows.map((row) => row.map(csvCell).join(",")).join("\n")}\n`, { mode: 0o600 });
  console.log(`Decrypted ${count} consent record(s) into ${outDir}.`);
}

const [command, ...args] = process.argv.slice(2);
if (command === "generate" && args.length === 1) await generate(args[0]);
else if (command === "decrypt" && args.length === 3) await decrypt(...args);
else {
  console.error("Usage:\n  consent-keys.mjs generate <out-dir>\n  consent-keys.mjs decrypt <private-key.pem> <CONSENT-dir> <out-dir>");
  process.exit(2);
}
