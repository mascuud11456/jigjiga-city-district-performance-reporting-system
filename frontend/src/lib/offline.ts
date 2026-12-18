/**
 * Offline drafts for district officers.
 *
 * Drafts are encrypted with AES-256-GCM (WebCrypto) before they are written to
 * IndexedDB. The key is a NON-EXTRACTABLE CryptoKey stored in IndexedDB itself, so
 * script cannot read the raw key and copying the browser's files off the device
 * does not reveal plaintext. Each draft carries a client_uuid; the server treats a
 * replayed client_uuid as the same submission, so syncing twice is harmless.
 * Logging out deletes the key and every draft.
 */
const DB = "jca-offline";
const STORE = "drafts";
const KEYSTORE = "keys";

export type Draft = {
  client_uuid: string;
  form_type: string;
  report_date: string;
  values: Record<string, string>;
  comments: string;
  challenges: string;
  details?: { remarks?: Record<string, string>; incidents?: Record<string, string>[]; prepared_by?: string };
  saved_at: string;
};

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1);
    req.onupgradeneeded = () => {
      req.result.createObjectStore(STORE, { keyPath: "id" });
      req.result.createObjectStore(KEYSTORE);
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

function tx<T>(store: string, mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  return open().then((db) => new Promise<T>((resolve, reject) => {
    const t = db.transaction(store, mode);
    const r = fn(t.objectStore(store));
    r.onsuccess = () => resolve(r.result);
    r.onerror = () => reject(r.error);
  }));
}

async function key(): Promise<CryptoKey> {
  const existing = await tx<CryptoKey | undefined>(KEYSTORE, "readonly", (s) => s.get("k"));
  if (existing) return existing;
  const k = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
  await tx(KEYSTORE, "readwrite", (s) => s.put(k, "k"));
  return k;
}

export async function saveDraft(d: Draft) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const data = new TextEncoder().encode(JSON.stringify(d));
  const ct = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await key(), data);
  await tx(STORE, "readwrite", (s) => s.put({ id: d.client_uuid, iv, ct }));
}

export async function listDrafts(): Promise<Draft[]> {
  const rows = await tx<any[]>(STORE, "readonly", (s) => s.getAll());
  const k = await key();
  const out: Draft[] = [];
  for (const r of rows) {
    try {
      const pt = await crypto.subtle.decrypt({ name: "AES-GCM", iv: r.iv }, k, r.ct);
      out.push(JSON.parse(new TextDecoder().decode(pt)));
    } catch { /* undecryptable (key reset) – ignore */ }
  }
  return out.sort((a, b) => a.saved_at.localeCompare(b.saved_at));
}

export async function deleteDraft(id: string) {
  await tx(STORE, "readwrite", (s) => s.delete(id));
}

export async function wipeOffline() {
  await tx(STORE, "readwrite", (s) => s.clear());
  await tx(KEYSTORE, "readwrite", (s) => s.clear());
}

export function newUuid() {
  return crypto.randomUUID();
}
