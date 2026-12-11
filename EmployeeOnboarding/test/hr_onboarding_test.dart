import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:path/path.dart' as p;
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

import 'package:employee_onboarding/core/utils/security_utils.dart';
import 'package:employee_onboarding/data/db/app_database.dart';
import 'package:employee_onboarding/data/models/client_site.dart';
import 'package:employee_onboarding/data/models/company_profile.dart';
import 'package:employee_onboarding/data/models/employee.dart';
import 'package:employee_onboarding/services/app_update_service.dart';
import 'package:employee_onboarding/services/attachment_service.dart';
import 'package:employee_onboarding/services/backup_service.dart';
import 'package:employee_onboarding/services/excel_service.dart';
import 'package:employee_onboarding/services/pdf_service.dart';
import 'package:employee_onboarding/services/trial_service.dart';

void main() {
  late Directory tempDir;

  setUpAll(() {
    sqfliteFfiInit();
    databaseFactory = databaseFactoryFfi;
  });

  setUp(() async {
    tempDir = await Directory.systemTemp.createTemp('hr_onboarding_test_');
    AppDatabase.instance.configureForTesting(p.join(tempDir.path, 'hr.db'));
    AttachmentService.instance.configureForTesting(tempDir.path);
    await AppDatabase.instance.database;
  });

  tearDown(() async {
    await AppDatabase.instance.close();
    if (await tempDir.exists()) {
      await tempDir.delete(recursive: true);
    }
  });

  test('SecurityUtils validates Aadhar, Mobile, Age, and 6-month expiry', () {
    expect(SecurityUtils.isValidAadhar('123456789012'), isTrue);
    expect(SecurityUtils.isValidAadhar('12345'), isFalse);
    expect(SecurityUtils.isValidMobile('9876543210'), isTrue);
    expect(SecurityUtils.isValidMobile('1234567890'), isFalse);

    final ref = DateTime(2026, 12, 6);
    expect(SecurityUtils.isWithinSixMonths('2026-07-01', referenceDate: ref),
        isTrue);
    expect(SecurityUtils.isWithinSixMonths('2026-01-01', referenceDate: ref),
        isFalse);
  });

  test('End-to-end DB, User Access, ID Generation, PDF & ZIP Backup/Restore',
      () async {
    final db = AppDatabase.instance;

    // 1. Verify seeded Admin & User
    final admin = await db.authenticate('admin', 'admin123');
    expect(admin, isNotNull);
    expect(admin!.isAdmin, isTrue);

    final operatorUser = await db.authenticate('hruser', 'user123');
    expect(operatorUser, isNotNull);
    expect(operatorUser!.canEntryNew, isTrue);
    expect(operatorUser.canUpdateEmployee, isFalse);

    // 2. Admin adds a custom Staff User with specific permissions
    await db.createUser(
      username: 'ravi.hr',
      fullName: 'Ravi Kumar',
      password: 'pass1234',
      role: 'user',
      canEntryNew: true,
      canUpdateEmployee: true,
      canViewReports: true,
      performedBy: 'admin',
    );
    final ravi = await db.authenticate('ravi.hr', 'pass1234');
    expect(ravi, isNotNull);
    expect(ravi!.canUpdateEmployee, isTrue);
    expect(ravi.canAdminSettings, isFalse);

    // 3. Create sample attachment file and onboard employee #1
    final sampleFile = File(p.join(tempDir.path, 'sample_doc.txt'));
    await sampleFile.writeAsString('sample-attachment');
    final savedAtt = await AttachmentService.instance.saveEmployeeAttachment(
      folderKey: 'draft_1',
      docKey: DocumentKeys.aadharFront,
      sourceFilePath: sampleFile.path,
    );

    final emp1 = await db.insertEmployee(
      Employee(
        employeeId: '',
        fullName: 'Suresh Sharma',
        gender: 'Male',
        maritalStatus: 'Married',
        fatherName: 'Ramesh Sharma',
        aadharNumber: '123456789012',
        mobileNumber: '9876543210',
        dob: '1995-05-15',
        age: 0,
        motherTongue: 'Hindi',
        permanentAddress: const AddressDetails(
          houseNo: '12-A',
          area: 'Madhapur',
          state: 'Telangana',
          pinCode: '500081',
        ),
        samePresentAddress: true,
        workExperiences: const [
          WorkExperience(
            slotIndex: 1,
            organisationName: 'ABC Infra',
            fromDate: '2020-01-01',
            toDate: '2023-12-31',
            designation: 'Supervisor',
            takeHomeSalary: '25000',
            reasonForLeaving: 'Better Opportunity',
          ),
        ],
        nomineeName: 'Anita Sharma',
        nomineeRelation: 'Spouse',
        nomineeAadhar: '987654321012',
        nomineeDob: '1997-08-20',
        nomineeMobile: '9876500001',
        medicalIssuedDate: DateTime.now().toIso8601String().split('T').first,
        bgvIssuedDate: DateTime.now().toIso8601String().split('T').first,
        attachments: {DocumentKeys.aadharFront: savedAtt},
      ),
      performedBy: 'ravi.hr',
    );
    expect(emp1.employeeId, 'PG000001');
    expect(emp1.age, greaterThan(20));

    // Finalize attachment path under PG000001
    final finalized = await AttachmentService.instance.finalizeDraftAttachments(
      employeeId: emp1.employeeId,
      draftMap: emp1.attachments,
    );
    await db.updateEmployee(
      emp1.copyWith(attachments: finalized),
      performedBy: 'ravi.hr',
    );

    // 4. Generate Bio-Data, ID Card & F&F PDFs
    final settings = await db.getCompanySettings();
    final bioPdf = await PdfService.instance.generateBioDataPdf(emp1, settings);
    final idPdf = await PdfService.instance.generateIdCardPdf(emp1, settings);
    expect(bioPdf.sublist(0, 4), equals([0x25, 0x50, 0x44, 0x46])); // %PDF
    expect(idPdf.sublist(0, 4), equals([0x25, 0x50, 0x44, 0x46]));

    // 5. Mark Left Employee & F&F PDF
    await db.updateLeftEmployeeDetails(
      employeeId: 'PG000001',
      leftDate: '2026-12-01',
      leftReason: 'Better Opportunity',
      fnfStatus: 'Settled',
      fnfAmount: '45000',
      fnfNotes: 'Cleared all assets',
      performedBy: 'admin',
    );
    final leftEmp = await db.getEmployeeById('PG000001');
    expect(leftEmp!.isLeft, isTrue);
    final fnfPdf =
        await PdfService.instance.generateFnfPdf(leftEmp, settings);
    expect(fnfPdf.sublist(0, 4), equals([0x25, 0x50, 0x44, 0x46]));

    // 6. Full ZIP Backup & Restore
    final backupOut = Directory(p.join(tempDir.path, 'backups'));
    await backupOut.create();
    final backupRes = await BackupService.instance
        .createFullBackupZip(outputDirectory: backupOut.path);
    expect(backupRes.employeeCount, 1);
    expect(backupRes.attachmentFileCount, greaterThanOrEqualTo(1));
    expect(await File(backupRes.zipFilePath).exists(), isTrue);

    // Add a second employee after backup, then restore backup & confirm rollback
    final emp2 = await db.insertEmployee(
      emp1.copyWith(id: null, employeeId: '', fullName: 'Temporary User'),
      performedBy: 'admin',
    );
    expect(emp2.employeeId, 'PG000002');

    final restoreRes =
        await BackupService.instance.restoreFromBackupZip(backupRes.zipFilePath);
    expect(restoreRes.restoredEmployees, 1);
    expect(await db.getEmployeeById('PG000002'), isNull);
    expect((await db.getEmployeeById('PG000001'))?.fullName, 'Suresh Sharma');

    // 7. Pre-Update Auto-Backup & Startup Auto-Reconnect + Update Manifest Parsing
    final preDir = Directory(p.join(tempDir.path, 'pre_update'));
    BackupService.instance.configurePreUpdateDirForTesting(preDir.path);
    final preBackup = await BackupService.instance
        .createPreUpdateBackupZip(fromVersion: '1.0.0');
    expect(preBackup.employeeCount, 1);

    // Simulate an empty DB after hypothetical clean install, verify auto-reconnect restores it
    await db.close();
    await File(await db.getDatabasePath()).delete();
    await db.database;
    expect((await db.getDashboardStats()).totalEmployees, 0);

    final reconnected =
        await BackupService.instance.autoReconnectPreUpdateBackupIfNeeded();
    expect(reconnected, isNotNull);
    expect(reconnected!.restoredEmployees, 1);
    expect((await db.getEmployeeById('PG000001'))?.fullName, 'Suresh Sharma');

    final manifestInfo = AppUpdateService.parseManifest({
      'version': '1.0.1',
      'version_code': 2,
      'release_date': '06-Dec-2026',
      'changes': ['New PDF template', 'Faster search'],
      'download_url':
          'https://raw.githubusercontent.com/beyondexcelsolution-web/Projects/main/EmployeeOnboarding/installer_output/Corporate_HR_Onboarding.apk',
      'filesize_bytes': 25000000,
    }, const LocalAppVersion(versionName: '1.0.0', versionCode: 1));
    expect(manifestInfo.hasUpdate, isTrue);
    expect(manifestInfo.changes.length, 2);

    // 8. 15-Day Demo Trial, Clock Tamper Check & Key Activation
    final day0 = DateTime(2026, 12, 1, 10, 0);
    await TrialService.resetTrialPeriod(days: 15, nowOverride: day0);
    final activeTrial = await TrialService.getTrialStatus(
        nowOverride: day0.add(const Duration(days: 5)));
    expect(activeTrial.isExpired, isFalse);
    expect(activeTrial.daysLeft, 10);

    // Clock rollback tamper check
    final tampered = await TrialService.getTrialStatus(
        nowOverride: day0.subtract(const Duration(hours: 3)));
    expect(tampered.isExpired, isTrue);

    // After 16 days, trial expires
    final expired = await TrialService.getTrialStatus(
        nowOverride: day0.add(const Duration(days: 16)));
    expect(expired.isExpired, isTrue);

    // Unlock lifetime with key
    final keyRes = await TrialService.activateWithKey('PGHR2026');
    expect(keyRes, KeyActivationType.lifetime);
    final unlocked = await TrialService.getTrialStatus(
        nowOverride: day0.add(const Duration(days: 90)));
    expect(unlocked.isActivated, isTrue);
    expect(unlocked.isExpired, isFalse);

    // 9. Multi-Company, Clients/Sites, Approval Workflow, Duplicate Aadhaar & Excel Export
    final comp2Id = await db.saveCompanyProfile(
      const CompanyProfile(
        companyName: 'PROBITY SECURITY PVT LTD',
        officeAddress: 'Hyderabad Branch',
        mobileNumber: '9888877776',
        email: 'sec@probitygroup.com',
        branches: [
          CompanyBranch(
            nickname: 'HYD-HQ',
            branchName: 'Madhapur Office',
            gstin: '36AABCP1234F1Z5',
            stateCode: '36',
          ),
        ],
        banks: [
          CompanyBank(
            nickname: 'HDFC-MAIN',
            bankName: 'HDFC Bank',
            accountHolderName: 'Probity Security Pvt Ltd',
            accountNumber: '50200012345678',
            ifscCode: 'HDFC0001234',
            branchName: 'Madhapur',
          ),
        ],
      ),
      performedBy: 'admin',
    );

    final clientId = await db.saveClient(
      ClientRecord(
        companyId: comp2Id,
        clientName: 'Apollo Logistics Ltd',
        billingAddress: 'Shamshabad Park',
        gstNo: '36AAACA9999B1Z2',
        gstState: 'Telangana',
        agreementNo: 'PO-2026-88',
        clientSegment: 'Logistics & Warehousing',
        services: 'Security Services',
        authorisedPersons: const [
          ContactPerson(
            personName: 'Vikram Rao',
            designation: 'Site Head',
            mobileNumber: '9123456780',
          ),
        ],
      ),
      performedBy: 'admin',
    );

    final siteId = await db.saveSite(
      ClientSite(
        clientId: clientId,
        unitName: 'Unit-A Warehouse',
        placeOfService: 'Shamshabad',
        contactPersons: const [
          ContactPerson(personName: 'Manoj', mobileNumber: '9111222333'),
        ],
      ),
      performedBy: 'admin',
    );

    final compSites = await db.getSites(clientId: clientId);
    expect(compSites.length, 1);
    expect(compSites.first.id, siteId);

    // User submits employee for Admin approval (should NOT generate PG ID yet)
    final pendingEmp = await db.submitEmployeeForApproval(
      Employee(
        employeeId: '',
        fullName: 'Kiran Kumar',
        gender: 'Male',
        maritalStatus: 'Single',
        fatherName: 'Mohan Kumar',
        aadharNumber: '555566667777',
        mobileNumber: '9888811111',
        dob: '1998-04-10',
        age: 0,
        motherTongue: 'Telugu',
        presentAddress: const AddressDetails(
          area: 'Kukatpally',
          village: 'Hyderabad',
          state: 'Telangana',
          pinCode: '500072',
        ),
        samePresentAddress: true,
        nomineeName: 'Mohan Kumar',
        nomineeRelation: 'Father',
        nomineeAadhar: '555566660000',
        nomineeDob: '1970-01-01',
        nomineeMobile: '9888822222',
        epfUan: '100999888777',
        epfNo: 'TS/HYD/001234',
        upiId: 'kiran@upi',
        companyId: comp2Id,
        companyName: 'PROBITY SECURITY PVT LTD',
        clientId: clientId,
        clientName: 'Apollo Logistics Ltd',
        siteId: siteId,
        siteName: 'Unit-A Warehouse',
      ),
      performedBy: 'ravi.hr',
    );
    expect(pendingEmp.isPendingApproval, isTrue);
    expect(pendingEmp.submissionRef, startsWith('REQ-'));
    expect(pendingEmp.createdBy, 'ravi.hr');

    // Approve valid submission -> generates shared PG000002 ID
    final approvedKiran = await db.approveEmployeeSubmission(
      pendingEmp,
      approvedBy: 'admin',
    );
    expect(approvedKiran.isApproved, isTrue);
    expect(approvedKiran.employeeId, 'PG000002');

    // Submit duplicate Aadhaar -> detected by duplicate check & blocked on approve
    final dupEntry = await db.submitEmployeeForApproval(
      pendingEmp.copyWith(id: null, employeeId: '', fullName: 'Kiran Duplicate'),
      performedBy: 'hruser',
    );
    final foundDups = await db.findDuplicateAadhaarEmployees(
      dupEntry.aadharNumber,
      excludeRowId: dupEntry.id,
    );
    expect(foundDups.length, 1);
    expect(foundDups.first.employeeId, 'PG000002');
    await expectLater(
      db.approveEmployeeSubmission(dupEntry, approvedBy: 'admin'),
      throwsA(isA<DuplicateAadhaarException>()),
    );
    await db.rejectEmployeeSubmission(
      dupEntry,
      reason: 'Duplicate Aadhaar detected',
      rejectedBy: 'admin',
    );

    // Company-branded PDF, All Employees Landscape PDF & Excel (.xlsx) export
    final comp2 = await db.getCompanyProfileById(comp2Id);
    final compIdCardPdf = await PdfService.instance.generateIdCardPdf(
      approvedKiran,
      settings,
      companyOverride: comp2,
    );
    expect(compIdCardPdf.sublist(0, 4), equals([0x25, 0x50, 0x44, 0x46]));

    final allEmps = await db.searchEmployees(approvalFilter: 'approved');
    final allPdf = await PdfService.instance.generateAllEmployeesPdf(
      allEmps,
      settings,
      companyOverride: comp2,
    );
    expect(allPdf.sublist(0, 4), equals([0x25, 0x50, 0x44, 0x46]));

    final xlsxBytes = ExcelService.instance.generateAllEmployeesXlsx(allEmps);
    expect(xlsxBytes.sublist(0, 2), equals([0x50, 0x4B])); // ZIP/XLSX PK header
  });
}
