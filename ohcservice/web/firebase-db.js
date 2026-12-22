// Live Firebase Firestore Data Engine for OHC SERVICES PWA
// Connects directly to `virendermobileapp` (same collections as the Android app — zero data loss!)

import { initializeApp } from "https://www.gstatic.com/firebasejs/10.14.1/firebase-app.js";
import {
  getFirestore,
  enableIndexedDbPersistence,
  collection,
  doc,
  getDoc,
  getDocs,
  setDoc,
  deleteDoc,
  onSnapshot,
  writeBatch,
  query,
  where
} from "https://www.gstatic.com/firebasejs/10.14.1/firebase-firestore.js";

const FIREBASE_CONFIG = {
  apiKey: "AIzaSyC3oDF7GsN2ywI9xqK45IlZ9ZNEQUjSXHQ",
  authDomain: "virendermobileapp.firebaseapp.com",
  projectId: "virendermobileapp",
  storageBucket: "virendermobileapp.firebasestorage.app",
  messagingSenderId: "898926327137",
  appId: "1:898926327137:android:548201ddcce9b3934c4120"
};

const app = initializeApp(FIREBASE_CONFIG);
export const db = getFirestore(app);

// Enable offline IndexedDB persistence so app stays fast & works offline on iPhone & Android
enableIndexedDbPersistence(db).catch(() => {
  // Multi-tab or private browsing fallback — Firestore still works online seamlessly
});

export const COLS = {
  OFFICE: "office_config",
  USERS: "users",
  ATTENDANCE: "attendance_records",
  HOLIDAYS: "holidays",
  LEAVES: "leave_requests",
  ADVANCES: "salary_advances",
  MISSED: "missed_punch_requests"
};

export const DEFAULT_OFFICE = {
  companyName: "OHC SERVICES",
  officeName: "Head Office - Main Branch",
  officeAddress: "Corporate Park, Main Road",
  latitude: 13.08665,
  longitude: 80.1871861,
  radiusMeters: 100,
  shiftStartTime: "09:30",
  shiftEndTime: "18:30",
  lateGraceMinutes: 15,
  blockMockLocation: true,
  requireWfhReason: true,
  requireFingerprint: true,
  enforceDeviceLock: true,
  updatedAt: 1
};

export async function fetchUsersAndOfficeFresh() {
  const [officeSnap, usersSnap] = await Promise.all([
    getDoc(doc(db, COLS.OFFICE, "main")),
    getDocs(collection(db, COLS.USERS))
  ]);
  const office = officeSnap.exists() ? { ...DEFAULT_OFFICE, ...officeSnap.data() } : { ...DEFAULT_OFFICE };
  const users = usersSnap.docs.map((d) => ({ id: d.id, ...d.data() }));
  return { office, users };
}

export function subscribeAllCollections(callbacks) {
  const unsubs = [];

  unsubs.push(
    onSnapshot(doc(db, COLS.OFFICE, "main"), (snap) => {
      if (snap.exists()) callbacks.onOffice({ ...DEFAULT_OFFICE, ...snap.data() });
    })
  );

  unsubs.push(
    onSnapshot(collection(db, COLS.USERS), (snap) => {
      const list = snap.docs.map((d) => ({ id: d.id, ...d.data() }));
      callbacks.onUsers(list);
    })
  );

  unsubs.push(
    onSnapshot(collection(db, COLS.ATTENDANCE), (snap) => {
      const list = snap.docs.map((d) => ({ id: d.id, ...d.data() }));
      callbacks.onAttendance(list);
    })
  );

  unsubs.push(
    onSnapshot(collection(db, COLS.HOLIDAYS), (snap) => {
      const list = snap.docs.map((d) => ({ id: d.id, ...d.data() }));
      callbacks.onHolidays(list);
    })
  );

  unsubs.push(
    onSnapshot(collection(db, COLS.LEAVES), (snap) => {
      const list = snap.docs.map((d) => ({ id: d.id, ...d.data() }));
      callbacks.onLeaves(list);
    })
  );

  unsubs.push(
    onSnapshot(collection(db, COLS.ADVANCES), (snap) => {
      const list = snap.docs.map((d) => ({ id: d.id, ...d.data() }));
      callbacks.onAdvances(list);
    })
  );

  unsubs.push(
    onSnapshot(collection(db, COLS.MISSED), (snap) => {
      const list = snap.docs.map((d) => ({ id: d.id, ...d.data() }));
      callbacks.onMissed(list);
    })
  );

  return () => unsubs.forEach((u) => { try { u(); } catch (_) {} });
}

export async function saveOfficeConfig(office) {
  const payload = { ...office, updatedAt: Date.now() };
  await setDoc(doc(db, COLS.OFFICE, "main"), payload, { merge: true });
  return payload;
}

export async function saveUser(user) {
  const id = user.id || `usr_${crypto.randomUUID().slice(0, 8)}`;
  const payload = {
    ...user,
    id,
    employeeCode: (user.employeeCode || "").trim(),
    fullName: (user.fullName || "").trim(),
    email: (user.email || "").trim().toLowerCase(),
    password: (user.password || "").trim(),
    department: (user.department || "General").trim(),
    designation: (user.designation || "Staff").trim(),
    phone: (user.phone || "").trim(),
    shiftStart: (user.shiftStart || "09:30").trim(),
    shiftEnd: (user.shiftEnd || "18:30").trim(),
    isActive: user.isActive !== false,
    updatedAt: Date.now()
  };
  await setDoc(doc(db, COLS.USERS, id), payload, { merge: true });
  return payload;
}

async function deleteDocsInBatches(docs) {
  for (let i = 0; i < docs.length; i += 400) {
    const chunk = docs.slice(i, i + 400);
    const batch = writeBatch(db);
    chunk.forEach((d) => batch.delete(d.ref));
    await batch.commit();
  }
}

export async function deleteUserCompletely(userId) {
  await deleteDoc(doc(db, COLS.USERS, userId));
  for (const col of [COLS.ATTENDANCE, COLS.LEAVES, COLS.ADVANCES, COLS.MISSED]) {
    const q = query(collection(db, col), where("userId", "==", userId));
    const snap = await getDocs(q);
    if (!snap.empty) await deleteDocsInBatches(snap.docs);
  }
}

export async function saveAttendanceRecord(record) {
  const payload = { ...record, updatedAt: Date.now() };
  await setDoc(doc(db, COLS.ATTENDANCE, payload.id), payload, { merge: true });
  return payload;
}

export async function saveHoliday(date, name) {
  const id = `hol_${date}`;
  const payload = { id, date, name: name.trim(), updatedAt: Date.now() };
  await setDoc(doc(db, COLS.HOLIDAYS, id), payload, { merge: true });
  return payload;
}

export async function removeHoliday(id) {
  await deleteDoc(doc(db, COLS.HOLIDAYS, id));
}

export async function saveLeaveRequest(req) {
  const id = req.id || `lv_${crypto.randomUUID().slice(0, 8)}`;
  const payload = { ...req, id, updatedAt: Date.now(), createdAt: req.createdAt || Date.now() };
  await setDoc(doc(db, COLS.LEAVES, id), payload, { merge: true });
  return payload;
}

export async function saveSalaryAdvance(req) {
  const id = req.id || `adv_${crypto.randomUUID().slice(0, 8)}`;
  const payload = { ...req, id, updatedAt: Date.now(), createdAt: req.createdAt || Date.now() };
  await setDoc(doc(db, COLS.ADVANCES, id), payload, { merge: true });
  return payload;
}

export async function saveMissedPunch(req) {
  const id = req.id || `mp_${crypto.randomUUID().slice(0, 8)}`;
  const payload = { ...req, id, updatedAt: Date.now(), createdAt: req.createdAt || Date.now() };
  await setDoc(doc(db, COLS.MISSED, id), payload, { merge: true });
  return payload;
}

export async function clearAllDataExceptAdmin(keepAdminId) {
  let deleted = 0;
  for (const col of [COLS.ATTENDANCE, COLS.HOLIDAYS, COLS.LEAVES, COLS.ADVANCES, COLS.MISSED]) {
    const snap = await getDocs(collection(db, col));
    if (!snap.empty) {
      await deleteDocsInBatches(snap.docs);
      deleted += snap.size;
    }
  }
  const uSnap = await getDocs(collection(db, COLS.USERS));
  const toDelete = uSnap.docs.filter((d) => d.id !== keepAdminId && d.data()?.id !== keepAdminId);
  if (toDelete.length) {
    await deleteDocsInBatches(toDelete);
    deleted += toDelete.length;
  }
  return deleted;
}

export async function clearAttendanceLogsOnly() {
  let deleted = 0;
  for (const col of [COLS.ATTENDANCE, COLS.MISSED]) {
    const snap = await getDocs(collection(db, col));
    if (!snap.empty) {
      await deleteDocsInBatches(snap.docs);
      deleted += snap.size;
    }
  }
  return deleted;
}
