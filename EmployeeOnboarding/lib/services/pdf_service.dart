import 'dart:typed_data';

import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;

import '../core/utils/security_utils.dart';
import '../data/models/company_profile.dart';
import '../data/models/company_settings.dart';
import '../data/models/employee.dart';
import 'attachment_service.dart';

/// Generates A4 Bio-Data, Corporate ID Card, and F&F Settlement PDFs.
class PdfService {
  PdfService._();

  static final PdfService instance = PdfService._();

  static const PdfColor _navy = PdfColor.fromInt(0xFF1B3B6F);
  static const PdfColor _slateBg = PdfColor.fromInt(0xFFF1F5F9);
  static const PdfColor _border = PdfColor.fromInt(0xFFCBD5E1);
  static const PdfColor _textDark = PdfColor.fromInt(0xFF0F172A);
  static const PdfColor _textMuted = PdfColor.fromInt(0xFF475569);

  Future<pw.MemoryImage?> _loadMemoryImage(String? relativePath) async {
    final file = await AttachmentService.instance.resolveFile(relativePath);
    if (file == null) return null;
    final lower = file.path.toLowerCase();
    if (!lower.endsWith('.jpg') &&
        !lower.endsWith('.jpeg') &&
        !lower.endsWith('.png')) {
      return null;
    }
    final bytes = await file.readAsBytes();
    return pw.MemoryImage(bytes);
  }

  CompanySettings _effectiveSettings(
    CompanySettings base,
    CompanyProfile? override,
  ) {
    if (override == null) return base;
    return base.copyWith(
      companyName: override.companyName,
      logoPath: override.logoPath,
      companyAddress: override.officeAddress,
      companyPhone: override.mobileNumber,
      companyEmail: override.email,
    );
  }

  /// Generates the A4 Corporate Employee Bio-Data PDF.
  Future<Uint8List> generateBioDataPdf(
    Employee emp,
    CompanySettings baseSettings, {
    CompanyProfile? companyOverride,
  }) async {
    final settings = _effectiveSettings(baseSettings, companyOverride);
    final doc = pw.Document();
    final photo = await _loadMemoryImage(emp.photoRelativePath);
    final logo = await _loadMemoryImage(settings.logoPath);

    final medValid = SecurityUtils.isWithinSixMonths(emp.medicalIssuedDate);
    final bgvValid = SecurityUtils.isWithinSixMonths(emp.bgvIssuedDate);

    doc.addPage(
      pw.MultiPage(
        pageFormat: PdfPageFormat.a4,
        margin: const pw.EdgeInsets.all(24),
        header: (ctx) => _buildHeader(
          title: 'EMPLOYEE ONBOARDING BIO-DATA',
          settings: settings,
          logo: logo,
          rightBadge: emp.employeeId,
        ),
        footer: (ctx) => pw.Container(
          padding: const pw.EdgeInsets.only(top: 6),
          decoration: const pw.BoxDecoration(
            border: pw.Border(top: pw.BorderSide(color: _border, width: 0.7)),
          ),
          child: pw.Row(
            mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
            children: [
              pw.Text(
                '${settings.companyName} | Confidential HR Record',
                style: const pw.TextStyle(fontSize: 8, color: _textMuted),
              ),
              pw.Text(
                'Page ${ctx.pageNumber} of ${ctx.pagesCount}',
                style: const pw.TextStyle(fontSize: 8, color: _textMuted),
              ),
            ],
          ),
        ),
        build: (ctx) => [
          // Top Profile Banner with Photo
          pw.Container(
            padding: const pw.EdgeInsets.all(10),
            decoration: pw.BoxDecoration(
              color: _slateBg,
              borderRadius: pw.BorderRadius.circular(6),
              border: pw.Border.all(color: _border, width: 0.8),
            ),
            child: pw.Row(
              crossAxisAlignment: pw.CrossAxisAlignment.start,
              children: [
                pw.Expanded(
                  child: pw.Column(
                    crossAxisAlignment: pw.CrossAxisAlignment.start,
                    children: [
                      pw.Text(
                        emp.fullName,
                        style: pw.TextStyle(
                          fontSize: 15,
                          fontWeight: pw.FontWeight.bold,
                          color: _navy,
                        ),
                      ),
                      pw.SizedBox(height: 3),
                      pw.Text(
                        'Employee ID: ${emp.employeeId}  |  Status: ${emp.status.toUpperCase()}'
                        '${emp.designation.isNotEmpty ? '  |  ${emp.designation}' : ''}',
                        style: const pw.TextStyle(
                            fontSize: 9.5, color: _textMuted),
                      ),
                      pw.SizedBox(height: 6),
                      pw.Wrap(
                        spacing: 14,
                        runSpacing: 4,
                        children: [
                          _miniStat('Mobile', emp.mobileNumber),
                          _miniStat('Aadhar', emp.aadharNumber),
                          _miniStat(
                            'DOB / Age',
                            '${SecurityUtils.formatDisplayDate(emp.dob)} (${emp.age} yrs)',
                          ),
                          _miniStat('Blood Group',
                              emp.bloodGroup.isEmpty ? '-' : emp.bloodGroup),
                        ],
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(width: 12),
                pw.Container(
                  width: 68,
                  height: 82,
                  decoration: pw.BoxDecoration(
                    color: PdfColors.white,
                    border: pw.Border.all(color: _border),
                  ),
                  child: photo != null
                      ? pw.Image(photo, fit: pw.BoxFit.cover)
                      : pw.Center(
                          child: pw.Text(
                            'PHOTO',
                            style: const pw.TextStyle(
                                fontSize: 8, color: _textMuted),
                          ),
                        ),
                ),
              ],
            ),
          ),
          pw.SizedBox(height: 12),

          _sectionTitle('1. Personal, Client & Site Details'),
          _twoColTable([
            ['Employee Full Name (Aadhar)', emp.fullName],
            ['Client Name', emp.clientName],
            ['Site / Unit Name', emp.siteName],
            ['Entered By (User)', emp.createdBy],
            ['Gender', emp.gender],
            ['Marital Status', emp.maritalStatus],
            ['Father\'s Name', emp.fatherName],
            if (emp.husbandName.isNotEmpty) ['Husband\'s Name', emp.husbandName],
            ['Mother\'s Name', emp.motherName],
            ['Personal Email', emp.email],
            ['Education', emp.educationalQualification],
            ['Mother Tongue', emp.motherTongue],
            ['Religion', emp.religion],
            ['Height / Weight', '${emp.height} / ${emp.weight}'],
            ['Identification Mark 1', emp.identificationMark1],
            ['Identification Mark 2', emp.identificationMark2],
            ['Joining Date', SecurityUtils.formatDisplayDate(emp.joiningDate)],
          ]),
          pw.SizedBox(height: 10),

          _sectionTitle('2. Present & Permanent Address Details'),
          _twoColTable([
            ['Present Address', emp.presentAddress.formattedSingleLine()],
            ['Pres. Police Station', emp.presentAddress.policeStation],
            [
              'Pres. Stay Period',
              '${emp.presentAddress.stayFrom} to ${emp.presentAddress.stayTo}'
            ],
            [
              'Permanent Address',
              emp.samePresentAddress
                  ? 'Same as Present Address'
                  : emp.permanentAddress.formattedSingleLine()
            ],
            ['Perm. Police Station', emp.permanentAddress.policeStation],
            [
              'Perm. Stay Period',
              '${emp.permanentAddress.stayFrom} to ${emp.permanentAddress.stayTo}'
            ],
          ]),
          pw.SizedBox(height: 10),

          _sectionTitle('3. Work Experience'),
          if (emp.workExperiences.isEmpty)
            pw.Text('Fresher / No prior work experience recorded.',
                style: const pw.TextStyle(fontSize: 9.5, color: _textMuted))
          else
            pw.TableHelper.fromTextArray(
              headerStyle: pw.TextStyle(
                fontSize: 8.5,
                fontWeight: pw.FontWeight.bold,
                color: PdfColors.white,
              ),
              headerDecoration: const pw.BoxDecoration(color: _navy),
              cellStyle: const pw.TextStyle(fontSize: 8.5, color: _textDark),
              border: pw.TableBorder.all(color: _border, width: 0.6),
              headers: [
                '#',
                'Organisation',
                'Period',
                'Designation',
                'Take Home',
                'Reason for Leaving'
              ],
              data: emp.workExperiences
                  .map((w) => [
                        '${w.slotIndex}',
                        w.organisationName,
                        '${w.fromDate} - ${w.toDate}',
                        w.designation,
                        w.takeHomeSalary,
                        w.reasonForLeaving,
                      ])
                  .toList(),
            ),
          pw.SizedBox(height: 10),

          _sectionTitle('4. Nominee & Reference Contact Details'),
          _twoColTable([
            ['Nominee Name', emp.nomineeName],
            ['Nominee Relation', emp.nomineeRelation],
            ['Nominee Aadhar', emp.nomineeAadhar],
            ['Nominee DOB', SecurityUtils.formatDisplayDate(emp.nomineeDob)],
            ['Nominee Mobile', emp.nomineeMobile],
            [
              'Family Reference 1',
              '${emp.family1Name} (${emp.family1Relation}) - ${emp.family1Mobile}'
            ],
            [
              'Family Reference 2',
              '${emp.family2Name} (${emp.family2Relation}) - ${emp.family2Mobile}'
            ],
            [
              'Neighbour Reference',
              '${emp.neighbourName} - ${emp.neighbourMobile} (${emp.neighbourAddress})'
            ],
            [
              'Friend Reference',
              '${emp.friendName} - ${emp.friendMobile} (${emp.friendAddress})'
            ],
          ]),
          pw.SizedBox(height: 10),

          _sectionTitle('5. Statutory, Insurance, Bank & UPI Details'),
          _twoColTable([
            ['EPF UAN Number', emp.epfUan],
            ['EPF No', emp.epfNo],
            ['ESI Number', emp.esiNumber],
            ['Health Insurance Co.', emp.insuranceCompany],
            ['Policy Number', emp.insuranceNumber],
            [
              'Policy Expiry Date',
              SecurityUtils.formatDisplayDate(emp.insuranceExpiry)
            ],
            ['Bank Name', emp.bankName],
            ['Account Number', emp.bankAccountNo],
            ['Account Holder Name', emp.bankHolderName],
            ['IFSC Code', emp.bankIfsc],
            ['Branch Name', emp.bankBranch],
            ['UPI No / ID', emp.upiId],
          ]),
          pw.SizedBox(height: 10),

          _sectionTitle('6. Verification & Document Checklist'),
          _twoColTable([
            [
              'Medical Certificate',
              'Issued: ${SecurityUtils.formatDisplayDate(emp.medicalIssuedDate)} '
                  '(${medValid ? 'Valid (within 6 months)' : 'Expired / Missing'})'
            ],
            [
              'Police (BGV) Verification',
              'Issued: ${SecurityUtils.formatDisplayDate(emp.bgvIssuedDate)} '
                  '(${bgvValid ? 'Valid (within 6 months)' : 'Expired / Missing'})'
            ],
            [
              'Attached Documents',
              emp.attachments.keys
                  .map((k) => DocumentKeys.labels[k] ?? k)
                  .join(', ')
            ],
          ]),
          pw.SizedBox(height: 24),

          pw.Row(
            mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
            children: [
              _signatureBox('Employee Signature'),
              _signatureBox('Verified By (HR)'),
              _signatureBox('Authorized Signatory'),
            ],
          ),
        ],
      ),
    );

    return doc.save();
  }

  /// Generates Corporate ID Card PDF (Front & Back on A4 sheet for clean printing).
  Future<Uint8List> generateIdCardPdf(
    Employee emp,
    CompanySettings baseSettings, {
    CompanyProfile? companyOverride,
  }) async {
    final settings = _effectiveSettings(baseSettings, companyOverride);
    final doc = pw.Document();
    final photo = await _loadMemoryImage(emp.photoRelativePath);
    final logo = await _loadMemoryImage(settings.logoPath);

    doc.addPage(
      pw.Page(
        pageFormat: PdfPageFormat.a4,
        margin: const pw.EdgeInsets.all(28),
        build: (ctx) => pw.Column(
          crossAxisAlignment: pw.CrossAxisAlignment.start,
          children: [
            _buildHeader(
              title: 'EMPLOYEE IDENTITY CARD (PRINT SHEET)',
              settings: settings,
              logo: logo,
              rightBadge: emp.employeeId,
            ),
            pw.SizedBox(height: 24),
            pw.Row(
              mainAxisAlignment: pw.MainAxisAlignment.spaceEvenly,
              crossAxisAlignment: pw.CrossAxisAlignment.start,
              children: [
                // FRONT CARD (CR80 scaled cleanly: 215 x 340 pt)
                pw.Container(
                  width: 215,
                  height: 340,
                  decoration: pw.BoxDecoration(
                    color: PdfColors.white,
                    borderRadius: pw.BorderRadius.circular(10),
                    border: pw.Border.all(color: _navy, width: 1.5),
                  ),
                  child: pw.Column(
                    children: [
                      pw.Container(
                        width: double.infinity,
                        padding: const pw.EdgeInsets.symmetric(
                            horizontal: 10, vertical: 10),
                        decoration: const pw.BoxDecoration(
                          color: _navy,
                          borderRadius: pw.BorderRadius.only(
                            topLeft: pw.Radius.circular(8),
                            topRight: pw.Radius.circular(8),
                          ),
                        ),
                        child: pw.Row(
                          children: [
                            if (logo != null) ...[
                              pw.Container(
                                width: 24,
                                height: 24,
                                color: PdfColors.white,
                                child: pw.Image(logo, fit: pw.BoxFit.contain),
                              ),
                              pw.SizedBox(width: 8),
                            ],
                            pw.Expanded(
                              child: pw.Text(
                                settings.companyName.toUpperCase(),
                                style: pw.TextStyle(
                                  color: PdfColors.white,
                                  fontSize: 10,
                                  fontWeight: pw.FontWeight.bold,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                      pw.SizedBox(height: 14),
                      pw.Container(
                        width: 84,
                        height: 98,
                        decoration: pw.BoxDecoration(
                          border: pw.Border.all(color: _navy, width: 1.2),
                          color: _slateBg,
                        ),
                        child: photo != null
                            ? pw.Image(photo, fit: pw.BoxFit.cover)
                            : pw.Center(
                                child: pw.Text('PHOTO',
                                    style: const pw.TextStyle(fontSize: 9)),
                              ),
                      ),
                      pw.SizedBox(height: 10),
                      pw.Padding(
                        padding: const pw.EdgeInsets.symmetric(horizontal: 10),
                        child: pw.Text(
                          emp.fullName.toUpperCase(),
                          textAlign: pw.TextAlign.center,
                          style: pw.TextStyle(
                            fontSize: 12,
                            fontWeight: pw.FontWeight.bold,
                            color: _navy,
                          ),
                        ),
                      ),
                      if (emp.designation.isNotEmpty) ...[
                        pw.SizedBox(height: 2),
                        pw.Text(
                          emp.designation,
                          style: const pw.TextStyle(
                              fontSize: 9.5, color: _textMuted),
                        ),
                      ],
                      pw.SizedBox(height: 8),
                      pw.Container(
                        padding: const pw.EdgeInsets.symmetric(
                            horizontal: 12, vertical: 4),
                        decoration: pw.BoxDecoration(
                          color: _slateBg,
                          borderRadius: pw.BorderRadius.circular(4),
                          border: pw.Border.all(color: _border),
                        ),
                        child: pw.Text(
                          'ID: ${emp.employeeId}',
                          style: pw.TextStyle(
                            fontSize: 11,
                            fontWeight: pw.FontWeight.bold,
                            color: _textDark,
                          ),
                        ),
                      ),
                      pw.SizedBox(height: 10),
                      pw.Padding(
                        padding: const pw.EdgeInsets.symmetric(horizontal: 14),
                        child: pw.Column(
                          children: [
                            _cardRow('Blood Group',
                                emp.bloodGroup.isEmpty ? '-' : emp.bloodGroup),
                            _cardRow('Mobile', emp.mobileNumber),
                            _cardRow(
                                'Joined',
                                SecurityUtils.formatDisplayDate(
                                    emp.joiningDate)),
                          ],
                        ),
                      ),
                      pw.Spacer(),
                      pw.Padding(
                        padding: const pw.EdgeInsets.symmetric(
                            horizontal: 18, vertical: 6),
                        child: pw.BarcodeWidget(
                          barcode: pw.Barcode.code128(),
                          data: emp.employeeId,
                          width: 140,
                          height: 24,
                          drawText: false,
                        ),
                      ),
                      pw.Container(
                        width: double.infinity,
                        padding: const pw.EdgeInsets.symmetric(vertical: 4),
                        color: _navy,
                        child: pw.Center(
                          child: pw.Text(
                            'IDENTITY CARD | FRONT',
                            style: const pw.TextStyle(
                                color: PdfColors.white, fontSize: 7.5),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),

                // BACK CARD
                pw.Container(
                  width: 215,
                  height: 340,
                  decoration: pw.BoxDecoration(
                    color: PdfColors.white,
                    borderRadius: pw.BorderRadius.circular(10),
                    border: pw.Border.all(color: _navy, width: 1.5),
                  ),
                  child: pw.Column(
                    crossAxisAlignment: pw.CrossAxisAlignment.start,
                    children: [
                      pw.Container(
                        width: double.infinity,
                        padding: const pw.EdgeInsets.all(10),
                        color: _slateBg,
                        child: pw.Text(
                          'EMPLOYEE & EMERGENCY INFO',
                          style: pw.TextStyle(
                            fontSize: 9.5,
                            fontWeight: pw.FontWeight.bold,
                            color: _navy,
                          ),
                        ),
                      ),
                      pw.Padding(
                        padding: const pw.EdgeInsets.all(12),
                        child: pw.Column(
                          crossAxisAlignment: pw.CrossAxisAlignment.start,
                          children: [
                            _cardRow('Father Name', emp.fatherName),
                            _cardRow('DOB',
                                SecurityUtils.formatDisplayDate(emp.dob)),
                            _cardRow('Emergency', emp.nomineeName),
                            _cardRow('Emergency Ph', emp.nomineeMobile),
                            pw.SizedBox(height: 8),
                            pw.Text(
                              'Residential Address:',
                              style: pw.TextStyle(
                                  fontSize: 8.5,
                                  fontWeight: pw.FontWeight.bold,
                                  color: _textDark),
                            ),
                            pw.SizedBox(height: 2),
                            pw.Text(
                              emp.presentAddress.isEmpty
                                  ? emp.permanentAddress.formattedSingleLine()
                                  : emp.presentAddress.formattedSingleLine(),
                              style: const pw.TextStyle(
                                  fontSize: 8, color: _textMuted),
                            ),
                            pw.SizedBox(height: 12),
                            pw.Divider(color: _border),
                            pw.SizedBox(height: 6),
                            pw.Text(
                              'If found, please return to:',
                              style: pw.TextStyle(
                                  fontSize: 8.5,
                                  fontWeight: pw.FontWeight.bold,
                                  color: _navy),
                            ),
                            pw.SizedBox(height: 2),
                            pw.Text(
                              '${settings.companyName}\n${settings.companyAddress}\n'
                              '${settings.companyPhone.isNotEmpty ? 'Tel: ${settings.companyPhone}' : ''}',
                              style: const pw.TextStyle(
                                  fontSize: 8, color: _textMuted),
                            ),
                          ],
                        ),
                      ),
                      pw.Spacer(),
                      pw.Padding(
                        padding: const pw.EdgeInsets.symmetric(
                            horizontal: 14, vertical: 10),
                        child: pw.Row(
                          mainAxisAlignment: pw.MainAxisAlignment.end,
                          children: [
                            pw.Column(
                              children: [
                                pw.Container(
                                    width: 75, height: 0.8, color: _textDark),
                                pw.SizedBox(height: 2),
                                pw.Text('Authorized Signatory',
                                    style: const pw.TextStyle(fontSize: 7.5)),
                              ],
                            ),
                          ],
                        ),
                      ),
                      pw.Container(
                        width: double.infinity,
                        padding: const pw.EdgeInsets.symmetric(vertical: 4),
                        color: _navy,
                        child: pw.Center(
                          child: pw.Text(
                            'IDENTITY CARD | BACK',
                            style: const pw.TextStyle(
                                color: PdfColors.white, fontSize: 7.5),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );

    return doc.save();
  }

  /// Generates Full & Final (F&F) Settlement PDF for Left Employees.
  Future<Uint8List> generateFnfPdf(
    Employee emp,
    CompanySettings baseSettings, {
    CompanyProfile? companyOverride,
  }) async {
    final settings = _effectiveSettings(baseSettings, companyOverride);
    final doc = pw.Document();
    final logo = await _loadMemoryImage(settings.logoPath);

    doc.addPage(
      pw.Page(
        pageFormat: PdfPageFormat.a4,
        margin: const pw.EdgeInsets.all(26),
        build: (ctx) => pw.Column(
          crossAxisAlignment: pw.CrossAxisAlignment.start,
          children: [
            _buildHeader(
              title: 'FULL & FINAL (F&F) SETTLEMENT REPORT',
              settings: settings,
              logo: logo,
              rightBadge: emp.employeeId,
            ),
            pw.SizedBox(height: 18),
            _sectionTitle('Employee Exit Summary'),
            _twoColTable([
              ['Employee ID', emp.employeeId],
              ['Employee Name', emp.fullName],
              ['Designation', emp.designation.isEmpty ? '-' : emp.designation],
              ['Mobile Number', emp.mobileNumber],
              ['Aadhar Number', emp.aadharNumber],
              ['Date of Joining', SecurityUtils.formatDisplayDate(emp.joiningDate)],
              ['Date of Leaving', SecurityUtils.formatDisplayDate(emp.leftDate)],
              ['Reason for Leaving', emp.leftReason.isEmpty ? '-' : emp.leftReason],
            ]),
            pw.SizedBox(height: 14),
            _sectionTitle('F&F Settlement & Bank Details'),
            _twoColTable([
              ['F&F Settlement Status', emp.fnfStatus],
              [
                'Settlement Amount (INR)',
                emp.fnfAmount.isEmpty ? '0.00' : emp.fnfAmount
              ],
              ['Bank Name', emp.bankName.isEmpty ? '-' : emp.bankName],
              ['Account Number', emp.bankAccountNo.isEmpty ? '-' : emp.bankAccountNo],
              ['IFSC Code', emp.bankIfsc.isEmpty ? '-' : emp.bankIfsc],
              ['EPF UAN / ESI', '${emp.epfUan} / ${emp.esiNumber}'],
              ['Remarks / Clearance Notes', emp.fnfNotes.isEmpty ? '-' : emp.fnfNotes],
            ]),
            pw.SizedBox(height: 28),
            pw.Container(
              padding: const pw.EdgeInsets.all(10),
              decoration: pw.BoxDecoration(
                color: _slateBg,
                borderRadius: pw.BorderRadius.circular(6),
                border: pw.Border.all(color: _border),
              ),
              child: pw.Text(
                'Declaration: All company assets, ID card, and operational handovers have been verified for ${emp.fullName} (${emp.employeeId}) as part of Full & Final settlement processing.',
                style: const pw.TextStyle(fontSize: 9.5, color: _textDark),
              ),
            ),
            pw.Spacer(),
            pw.Row(
              mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
              children: [
                _signatureBox('Employee Acceptance'),
                _signatureBox('HR Clearance'),
                _signatureBox('Accounts / Director'),
              ],
            ),
          ],
        ),
      ),
    );

    return doc.save();
  }

  /// Generates All Employees Register PDF in A4 Landscape (Admin Portal #4.3).
  Future<Uint8List> generateAllEmployeesPdf(
    List<Employee> employees,
    CompanySettings baseSettings, {
    CompanyProfile? companyOverride,
  }) async {
    final settings = _effectiveSettings(baseSettings, companyOverride);
    final doc = pw.Document();
    final logo = await _loadMemoryImage(settings.logoPath);

    doc.addPage(
      pw.MultiPage(
        pageFormat: PdfPageFormat.a4.landscape,
        margin: const pw.EdgeInsets.all(20),
        header: (ctx) => _buildHeader(
          title: 'ALL EMPLOYEES MASTER REGISTER (${employees.length})',
          settings: settings,
          logo: logo,
          rightBadge: 'OPERATIONS',
        ),
        footer: (ctx) => pw.Align(
          alignment: pw.Alignment.centerRight,
          child: pw.Text(
            'Page ${ctx.pageNumber} of ${ctx.pagesCount}',
            style: const pw.TextStyle(fontSize: 8, color: _textMuted),
          ),
        ),
        build: (ctx) => [
          pw.TableHelper.fromTextArray(
            headerStyle: pw.TextStyle(
              fontSize: 8,
              fontWeight: pw.FontWeight.bold,
              color: PdfColors.white,
            ),
            headerDecoration: const pw.BoxDecoration(color: _navy),
            cellStyle: const pw.TextStyle(fontSize: 7.5, color: _textDark),
            border: pw.TableBorder.all(color: _border, width: 0.5),
            cellPadding:
                const pw.EdgeInsets.symmetric(horizontal: 4, vertical: 3),
            headers: [
              'Emp ID',
              'Full Name',
              'Client / Site',
              'Designation',
              'Mobile',
              'Aadhaar',
              'Joined',
              'Entered By',
              'Status',
            ],
            data: employees
                .map((e) => [
                      e.displayCode,
                      e.fullName,
                      '${e.clientName}${e.siteName.isNotEmpty ? ' / ${e.siteName}' : ''}',
                      e.designation.isEmpty ? '-' : e.designation,
                      e.mobileNumber,
                      e.aadharNumber,
                      SecurityUtils.formatDisplayDate(e.joiningDate),
                      e.createdBy,
                      e.status.toUpperCase(),
                    ])
                .toList(),
          ),
        ],
      ),
    );

    return doc.save();
  }

  pw.Widget _buildHeader({
    required String title,
    required CompanySettings settings,
    pw.MemoryImage? logo,
    required String rightBadge,
  }) {
    return pw.Container(
      margin: const pw.EdgeInsets.only(bottom: 12),
      padding: const pw.EdgeInsets.all(10),
      decoration: const pw.BoxDecoration(
        color: _navy,
        borderRadius: pw.BorderRadius.all(pw.Radius.circular(6)),
      ),
      child: pw.Row(
        children: [
          if (logo != null) ...[
            pw.Container(
              width: 34,
              height: 34,
              color: PdfColors.white,
              padding: const pw.EdgeInsets.all(2),
              child: pw.Image(logo, fit: pw.BoxFit.contain),
            ),
            pw.SizedBox(width: 10),
          ],
          pw.Expanded(
            child: pw.Column(
              crossAxisAlignment: pw.CrossAxisAlignment.start,
              children: [
                pw.Text(
                  settings.companyName.toUpperCase(),
                  style: pw.TextStyle(
                    color: PdfColors.white,
                    fontSize: 12.5,
                    fontWeight: pw.FontWeight.bold,
                  ),
                ),
                pw.Text(
                  title,
                  style: const pw.TextStyle(
                    color: PdfColor.fromInt(0xFFDBEAFE),
                    fontSize: 9,
                  ),
                ),
              ],
            ),
          ),
          pw.Container(
            padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
            decoration: pw.BoxDecoration(
              color: PdfColors.white,
              borderRadius: pw.BorderRadius.circular(4),
            ),
            child: pw.Text(
              rightBadge,
              style: pw.TextStyle(
                color: _navy,
                fontSize: 10,
                fontWeight: pw.FontWeight.bold,
              ),
            ),
          ),
        ],
      ),
    );
  }

  pw.Widget _sectionTitle(String text) {
    return pw.Container(
      width: double.infinity,
      margin: const pw.EdgeInsets.only(bottom: 5),
      padding: const pw.EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: const pw.BoxDecoration(
        color: _slateBg,
        border: pw.Border(left: pw.BorderSide(color: _navy, width: 3)),
      ),
      child: pw.Text(
        text,
        style: pw.TextStyle(
          fontSize: 10,
          fontWeight: pw.FontWeight.bold,
          color: _navy,
        ),
      ),
    );
  }

  pw.Widget _twoColTable(List<List<String>> rows) {
    return pw.TableHelper.fromTextArray(
      border: pw.TableBorder.all(color: _border, width: 0.5),
      cellPadding: const pw.EdgeInsets.symmetric(horizontal: 6, vertical: 4),
      columnWidths: {
        0: const pw.FlexColumnWidth(1.4),
        1: const pw.FlexColumnWidth(2.6),
      },
      data: rows
          .map((r) => [
                r[0],
                r[1].trim().isEmpty ? '-' : r[1],
              ])
          .toList(),
      cellStyle: const pw.TextStyle(fontSize: 8.8, color: _textDark),
    );
  }

  pw.Widget _miniStat(String label, String value) {
    return pw.RichText(
      text: pw.TextSpan(
        children: [
          pw.TextSpan(
            text: '$label: ',
            style: pw.TextStyle(
              fontSize: 8.5,
              fontWeight: pw.FontWeight.bold,
              color: _textMuted,
            ),
          ),
          pw.TextSpan(
            text: value,
            style: const pw.TextStyle(fontSize: 8.5, color: _textDark),
          ),
        ],
      ),
    );
  }

  pw.Widget _cardRow(String label, String value) {
    return pw.Padding(
      padding: const pw.EdgeInsets.only(bottom: 3),
      child: pw.Row(
        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
        children: [
          pw.Text(
            '$label:',
            style: pw.TextStyle(
                fontSize: 8, fontWeight: pw.FontWeight.bold, color: _textMuted),
          ),
          pw.SizedBox(width: 4),
          pw.Expanded(
            child: pw.Text(
              value.trim().isEmpty ? '-' : value,
              textAlign: pw.TextAlign.right,
              style: const pw.TextStyle(fontSize: 8, color: _textDark),
            ),
          ),
        ],
      ),
    );
  }

  pw.Widget _signatureBox(String label) {
    return pw.Column(
      children: [
        pw.Container(width: 130, height: 0.8, color: _textDark),
        pw.SizedBox(height: 4),
        pw.Text(label,
            style: const pw.TextStyle(fontSize: 8.5, color: _textMuted)),
      ],
    );
  }
}
