// Real Excel (.xlsx) & Corporate PDF (.pdf) Export Engine for OHC SERVICES PWA

const STATUS_LABELS = {
  PRESENT_OFFICE: "Present (Office)",
  PRESENT_WFH: "Present (WFH)",
  WFH_PENDING: "WFH Pending",
  WFH_REJECTED: "WFH Rejected",
  HALF_DAY: "Half Day",
  ON_LEAVE: "On Leave",
  ABSENT: "Absent"
};

export function statusLabel(s) {
  return STATUS_LABELS[s] || s || "Absent";
}

export function fmtMinutes(mins) {
  if (!mins || mins <= 0) return "--";
  return `${Math.floor(mins / 60)}h ${mins % 60}m`;
}

export function fmtDistance(m) {
  if (m === null || m === undefined || Number.isNaN(Number(m))) return "--";
  const num = Number(m);
  return num < 1000 ? `${Math.round(num)} m` : `${(num / 1000).toFixed(2)} km`;
}

function buildRows(records, usersMap) {
  return [...records]
    .sort((a, b) => (b.date || "").localeCompare(a.date || ""))
    .map((r) => {
      const u = usersMap[r.userId] || {};
      return {
        "Emp Code": u.employeeCode || "-",
        "Employee Name": u.fullName || r.userId,
        "Department": u.department || "-",
        "Role": u.role || "-",
        "Date": r.date || "-",
        "Status": statusLabel(r.status),
        "Work Mode": r.workMode || "-",
        "Check-In": r.checkInTime || "--",
        "Check-Out": r.checkOutTime || "--",
        "Hours": fmtMinutes(r.workingMinutes),
        "Punctuality": r.isLate ? `Late (+${r.lateMinutes || 0}m)` : "On Time",
        "Distance": fmtDistance(r.distanceMeters),
        "Biometric": r.biometricVerified ? "Verified" : "-",
        "WFH Reason": r.wfhReason || "",
        "Approved By": r.approvedByName || "",
        "Remark": r.approvalRemark || ""
      };
    });
}

export function exportAttendanceExcel({ title, fileName, records, usersMap }) {
  if (!window.XLSX) throw new Error("Excel library is still loading. Please retry in 2 seconds.");
  const rows = buildRows(records, usersMap);
  const sheetData = rows.length ? rows : [{ Info: "No attendance records found for this filter." }];
  const ws = window.XLSX.utils.json_to_sheet(sheetData);
  ws["!cols"] = [
    { wch: 11 }, { wch: 20 }, { wch: 15 }, { wch: 11 }, { wch: 12 },
    { wch: 17 }, { wch: 13 }, { wch: 10 }, { wch: 10 }, { wch: 10 },
    { wch: 14 }, { wch: 12 }, { wch: 11 }, { wch: 28 }, { wch: 18 }, { wch: 24 }
  ];
  const wb = window.XLSX.utils.book_new();
  window.XLSX.utils.book_append_sheet(wb, ws, "Attendance Report");
  window.XLSX.writeFile(wb, `${fileName}.xlsx`);
}

export function exportAttendancePdf({ companyName, title, subtitle, fileName, records, usersMap }) {
  if (!window.jspdf?.jsPDF) throw new Error("PDF library is still loading. Please retry in 2 seconds.");
  const { jsPDF } = window.jspdf;
  const doc = new jsPDF({ orientation: "landscape", unit: "pt", format: "a4" });

  // OHC Branded Header
  doc.setFillColor(13, 148, 136);
  doc.roundedRect(28, 22, 786, 48, 6, 6, "F");
  doc.setTextColor(255, 255, 255);
  doc.setFontSize(15);
  doc.setFont("helvetica", "bold");
  doc.text(`${companyName}  •  ${title}`, 42, 43);
  doc.setFontSize(9.5);
  doc.setFont("helvetica", "normal");
  doc.text(`${subtitle}  |  Generated: ${new Date().toLocaleString()}`, 42, 59);

  // Summary strip
  const officeCnt = records.filter((r) => r.status === "PRESENT_OFFICE").length;
  const wfhCnt = records.filter((r) => r.status === "PRESENT_WFH").length;
  const pendCnt = records.filter((r) => r.status === "WFH_PENDING").length;
  const lateCnt = records.filter((r) => r.isLate).length;
  const absCnt = records.filter((r) => r.status === "ABSENT" || r.status === "WFH_REJECTED").length;

  doc.setFillColor(234, 242, 248);
  doc.roundedRect(28, 78, 786, 26, 4, 4, "F");
  doc.setTextColor(30, 41, 82);
  doc.setFontSize(9.5);
  doc.setFont("helvetica", "bold");
  doc.text(
    `Total Logs: ${records.length}   |   Office: ${officeCnt}   |   WFH Approved: ${wfhCnt}   |   WFH Pending: ${pendCnt}   |   Late: ${lateCnt}   |   Absent: ${absCnt}`,
    40,
    95
  );

  const rows = buildRows(records, usersMap);
  const body = rows.map((r) => [
    r["Emp Code"], r["Employee Name"], r["Department"], r["Date"],
    r["Status"], r["Check-In"], r["Check-Out"], r["Hours"],
    r["Punctuality"], r["Distance"],
    [r["WFH Reason"], r["Approved By"] ? `By ${r["Approved By"]}` : "", r["Remark"]].filter(Boolean).join(" • ") || "-"
  ]);

  doc.autoTable({
    startY: 114,
    margin: { left: 28, right: 28 },
    head: [["Code", "Employee", "Department", "Date", "Status", "In", "Out", "Hrs", "Late", "Dist", "Reason / Remark"]],
    body: body.length ? body : [["-", "No attendance records found", "-", "-", "-", "-", "-", "-", "-", "-", "-"]],
    headStyles: { fillColor: [30, 41, 82], textColor: 255, fontSize: 8.5, fontStyle: "bold" },
    bodyStyles: { fontSize: 8, textColor: [15, 23, 42] },
    alternateRowStyles: { fillColor: [248, 251, 253] }
  });

  doc.save(`${fileName}.pdf`);
}

export function exportSalaryAdvanceExcel({ companyName, yearMonth, advances, usersMap }) {
  if (!window.XLSX) throw new Error("Excel library is still loading.");
  const rows = advances.map((a) => {
    const u = usersMap[a.userId] || {};
    return {
      "Emp Code": u.employeeCode || "-",
      "Employee Name": u.fullName || a.userId,
      "Department": u.department || "-",
      "Date": a.requestDate || "-",
      "Amount (INR)": Number(a.amount || 0),
      "Status": a.status || "PENDING",
      "Reason": a.reason || "",
      "Reviewed By": a.reviewedByName || "",
      "Remark": a.reviewRemark || ""
    };
  });
  const ws = window.XLSX.utils.json_to_sheet(rows.length ? rows : [{ Info: "No salary advance records." }]);
  const wb = window.XLSX.utils.book_new();
  window.XLSX.utils.book_append_sheet(wb, ws, "Salary Advance");
  window.XLSX.writeFile(wb, `AttendPro_SalaryAdvance_${yearMonth}.xlsx`);
}

export function exportSalaryAdvancePdf({ companyName, yearMonth, advances, usersMap }) {
  if (!window.jspdf?.jsPDF) throw new Error("PDF library is still loading.");
  const { jsPDF } = window.jspdf;
  const doc = new jsPDF({ orientation: "landscape", unit: "pt", format: "a4" });
  const totalAmt = advances.reduce((sum, a) => sum + Number(a.amount || 0), 0);

  doc.setFillColor(13, 148, 136);
  doc.roundedRect(28, 22, 786, 48, 6, 6, "F");
  doc.setTextColor(255, 255, 255);
  doc.setFontSize(15);
  doc.setFont("helvetica", "bold");
  doc.text(`${companyName}  •  Salary Advance Register (${yearMonth})`, 42, 43);
  doc.setFontSize(9.5);
  doc.setFont("helvetica", "normal");
  doc.text(`Total Requests: ${advances.length}  |  Total Amount: INR ${Math.round(totalAmt)}  |  Generated: ${new Date().toLocaleString()}`, 42, 59);

  const body = advances.map((a) => {
    const u = usersMap[a.userId] || {};
    return [
      u.employeeCode || "-", u.fullName || a.userId, u.department || "-",
      a.requestDate || "-", `INR ${Math.round(Number(a.amount || 0))}`,
      a.status || "PENDING", a.reason || "-", a.reviewedByName || "-", a.reviewRemark || "-"
    ];
  });

  doc.autoTable({
    startY: 82,
    margin: { left: 28, right: 28 },
    head: [["Code", "Employee", "Department", "Date", "Amount", "Status", "Reason", "Reviewed By", "Remark"]],
    body: body.length ? body : [["-", "No salary advance records", "-", "-", "-", "-", "-", "-", "-"]],
    headStyles: { fillColor: [30, 41, 82], textColor: 255, fontSize: 8.5, fontStyle: "bold" },
    bodyStyles: { fontSize: 8, textColor: [15, 23, 42] },
    alternateRowStyles: { fillColor: [248, 251, 253] }
  });

  doc.save(`AttendPro_SalaryAdvance_${yearMonth}.pdf`);
}
