import 'dart:convert';
import 'dart:typed_data';

import 'package:archive/archive.dart';

import '../core/utils/security_utils.dart';
import '../data/models/employee.dart';

/// Pure-Dart Microsoft Excel (.xlsx) exporter for All Employees Data (Admin Portal #4.3).
class ExcelService {
  ExcelService._();

  static final ExcelService instance = ExcelService._();

  Uint8List generateAllEmployeesXlsx(List<Employee> employees) {
    final headers = <String>[
      'Employee ID',
      'Approval Status',
      'Status',
      'Full Name (Aadhar)',
      'Entered By',
      'Company',
      'Client Name',
      'Site / Unit Name',
      'Designation',
      'Joining Date',
      'Gender',
      'Marital Status',
      'Father Name',
      'Husband Name',
      'Aadhar Number',
      'Mobile Number',
      'Email ID',
      'DOB',
      'Age',
      'Mother Tongue',
      'Blood Group',
      'Present Address',
      'Permanent Address',
      'EPF UAN',
      'EPF No',
      'ESI Number',
      'Bank Name',
      'Account Number',
      'IFSC Code',
      'UPI ID',
      'Nominee Name',
      'Nominee Relation',
      'Nominee Mobile',
      'Left Date',
      'Left Reason',
      'F&F Status',
      'F&F Amount',
    ];

    final rows = <List<String>>[
      headers,
      ...employees.map((e) => [
            e.displayCode,
            e.approvalStatus.toUpperCase(),
            e.status.toUpperCase(),
            e.fullName,
            e.createdBy,
            e.companyName,
            e.clientName,
            e.siteName,
            e.designation,
            SecurityUtils.formatDisplayDate(e.joiningDate),
            e.gender,
            e.maritalStatus,
            e.fatherName,
            e.husbandName,
            e.aadharNumber,
            e.mobileNumber,
            e.email,
            SecurityUtils.formatDisplayDate(e.dob),
            '${e.age}',
            e.motherTongue,
            e.bloodGroup,
            e.presentAddress.formattedSingleLine(),
            e.permanentAddress.formattedSingleLine(),
            e.epfUan,
            e.epfNo,
            e.esiNumber,
            e.bankName,
            e.bankAccountNo,
            e.bankIfsc,
            e.upiId,
            e.nomineeName,
            e.nomineeRelation,
            e.nomineeMobile,
            SecurityUtils.formatDisplayDate(e.leftDate),
            e.leftReason,
            e.fnfStatus,
            e.fnfAmount,
          ]),
    ];

    final sheetXml = _buildWorksheetXml(rows);
    final archive = Archive();

    _addTextFile(archive, '[Content_Types].xml', _contentTypesXml);
    _addTextFile(archive, '_rels/.rels', _rootRelsXml);
    _addTextFile(archive, 'xl/workbook.xml', _workbookXml);
    _addTextFile(archive, 'xl/_rels/workbook.xml.rels', _workbookRelsXml);
    _addTextFile(archive, 'xl/styles.xml', _stylesXml);
    _addTextFile(archive, 'xl/worksheets/sheet1.xml', sheetXml);

    final encoded = ZipEncoder().encode(archive);
    return Uint8List.fromList(encoded);
  }

  void _addTextFile(Archive archive, String name, String content) {
    final bytes = utf8.encode(content);
    archive.addFile(ArchiveFile(name, bytes.length, bytes));
  }

  String _buildWorksheetXml(List<List<String>> rows) {
    final sb = StringBuffer()
      ..write('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>')
      ..write(
          '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">')
      ..write('<sheetData>');

    for (int r = 0; r < rows.length; r++) {
      final rowIndex = r + 1;
      final styleAttr = r == 0 ? ' s="1"' : '';
      sb.write('<row r="$rowIndex">');
      final cells = rows[r];
      for (int c = 0; c < cells.length; c++) {
        final colRef = _columnName(c);
        final escaped = _xmlEscape(cells[c]);
        sb.write(
          '<c r="$colRef$rowIndex" t="inlineStr"$styleAttr><is><t>$escaped</t></is></c>',
        );
      }
      sb.write('</row>');
    }

    sb.write('</sheetData></worksheet>');
    return sb.toString();
  }

  String _columnName(int index) {
    var n = index;
    var name = '';
    while (n >= 0) {
      name = String.fromCharCode((n % 26) + 65) + name;
      n = (n ~/ 26) - 1;
    }
    return name;
  }

  String _xmlEscape(String input) {
    return input
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
        .replaceAll("'", '&apos;');
  }

  static const String _contentTypesXml = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>''';

  static const String _rootRelsXml = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>''';

  static const String _workbookXml = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="All Employees" sheetId="1" r:id="rId1"/>
  </sheets>
</workbook>''';

  static const String _workbookRelsXml = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>''';

  static const String _stylesXml = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="2">
    <font><sz val="11"/><name val="Calibri"/></font>
    <font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
  </fonts>
  <fills count="3">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF1B3B6F"/></patternFill></fill>
  </fills>
  <borders count="1">
    <border><left/><right/><top/><bottom/><diagonal/></border>
  </borders>
  <cellStyleXfs count="1">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>
  </cellStyleXfs>
  <cellXfs count="2">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>
  </cellXfs>
</styleSheet>''';
}
