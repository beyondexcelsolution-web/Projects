import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:share_plus/share_plus.dart';
import '../models/khata_entry.dart';
import '../database/db_helper.dart';

class KhataScreen extends StatefulWidget {
  const KhataScreen({super.key});

  @override
  State<KhataScreen> createState() => _KhataScreenState();
}

class _KhataScreenState extends State<KhataScreen> {
  List<KhataCustomerSummary> _allCustomers = [];
  double _totalMarketUdhar = 0.0;
  bool _isLoading = true;
  String _searchQuery = '';
  String _selectedFilter = 'PENDING'; // 'PENDING', 'ALL', 'CLEARED'
  final TextEditingController _searchController = TextEditingController();

  @override
  void initState() {
    super.initState();
    _loadKhataData();
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _loadKhataData() async {
    setState(() => _isLoading = true);
    final customers = await DatabaseHelper.instance.getKhataCustomerSummaries();
    final total = await DatabaseHelper.instance.getTotalUdharGiven();
    if (mounted) {
      setState(() {
        _allCustomers = customers;
        _totalMarketUdhar = total;
        _isLoading = false;
      });
    }
  }

  List<KhataCustomerSummary> get _filteredCustomers {
    return _allCustomers.where((cust) {
      // Search filter
      final q = _searchQuery.trim().toLowerCase();
      if (q.isNotEmpty) {
        final nameMatch = cust.customerName.toLowerCase().contains(q);
        final phoneMatch = cust.customerPhone.contains(q);
        if (!nameMatch && !phoneMatch) return false;
      }

      // Tab filter
      if (_selectedFilter == 'PENDING') {
        return cust.balance > 0.01;
      } else if (_selectedFilter == 'CLEARED') {
        return cust.balance <= 0.01;
      }
      return true; // 'ALL'
    }).toList();
  }

  static const MethodChannel _nativeChannel = MethodChannel('com.kiranastore.pos/feedback');

  // Direct WhatsApp Reminder Launch
  Future<void> _sendWhatsAppReminder(KhataCustomerSummary customer) async {
    final cleanPhone = customer.customerPhone.replaceAll(RegExp(r'[^0-9]'), '');
    String formattedPhone = cleanPhone;
    if (formattedPhone.length == 10) {
      formattedPhone = '91$formattedPhone';
    }

    final message = '''
🙏 *Namaste ${customer.customerName} ji*,

Yeh *Shri Kirana Store* ki taraf se aapke udhar khate ka payment reminder hai:

💰 *Kul Baki Rashi (Total Outstanding):* ₹${customer.balance.toStringAsFixed(2)}

Kripya dukan par aakar ya UPI dwara apna pending balance clear karein.
UPI ID: kirana@upi

Dhanyawad!
🏪 *Shri Kirana Store*
'''.trim();

    try {
      final res = await _nativeChannel.invokeMethod('openWhatsApp', {
        'phone': formattedPhone,
        'text': message,
      });
      if (res == true) return;
    } catch (_) {}

    // Fallback to share sheet
    await Share.share(message, subject: 'Kirana Store Outstanding Balance Reminder');
  }

  // Receive Payment (Udhar Vasooli / Settlement Dialog)
  Future<void> _showReceivePaymentDialog(KhataCustomerSummary customer) async {
    final amountController = TextEditingController();
    final noteController = TextEditingController(text: 'Payment Received (Cash / UPI)');
    double currentDue = customer.balance;

    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) {
        return StatefulBuilder(
          builder: (context, setModalState) {
            final payingAmount = double.tryParse(amountController.text.trim()) ?? 0.0;
            final remainingDue = currentDue - payingAmount;

            return Padding(
              padding: EdgeInsets.only(
                left: 18,
                right: 18,
                top: 18,
                bottom: MediaQuery.of(ctx).viewInsets.bottom + 18,
              ),
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    // Header
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Row(
                          children: [
                            const Text('💵', style: TextStyle(fontSize: 22)),
                            const SizedBox(width: 8),
                            Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  'Receive Payment (Jama)',
                                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: Colors.teal.shade900),
                                ),
                                Text(
                                  customer.customerName,
                                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.black87),
                                ),
                              ],
                            ),
                          ],
                        ),
                        IconButton(
                          icon: const Icon(Icons.close),
                          onPressed: () => Navigator.pop(ctx),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),

                    // Customer Outstanding Balance Banner
                    Container(
                      width: double.infinity,
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: Colors.red.shade50,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: Colors.red.shade200),
                      ),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text('Current Outstanding Due:', style: TextStyle(fontSize: 11, color: Colors.black54)),
                              Text(
                                '₹${currentDue.toStringAsFixed(2)}',
                                style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold, color: Colors.red.shade900),
                              ),
                            ],
                          ),
                          ElevatedButton(
                            style: ElevatedButton.styleFrom(
                              backgroundColor: Colors.teal.shade700,
                              foregroundColor: Colors.white,
                              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                            ),
                            onPressed: () {
                              setModalState(() {
                                amountController.text = currentDue > 0 ? currentDue.toStringAsFixed(2) : '0';
                              });
                            },
                            child: const Text('✓ Full Pay', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 14),

                    // Amount Received Field
                    const Text('Amount Paying Now (₹) *', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                    const SizedBox(height: 6),
                    TextField(
                      controller: amountController,
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      autofocus: true,
                      style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: Colors.teal.shade900),
                      decoration: InputDecoration(
                        prefixText: '₹ ',
                        hintText: '0.00',
                        border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                        isDense: true,
                      ),
                      onChanged: (_) => setModalState(() {}),
                    ),
                    const SizedBox(height: 12),

                    // Live Dynamic Remaining Balance Card
                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: remainingDue <= 0.01 ? Colors.green.shade50 : Colors.amber.shade50,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(
                          color: remainingDue <= 0.01 ? Colors.green.shade300 : Colors.amber.shade400,
                        ),
                      ),
                      child: Column(
                        children: [
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              const Text('Previous Due:', style: TextStyle(fontSize: 12, color: Colors.black87)),
                              Text('₹${currentDue.toStringAsFixed(2)}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                            ],
                          ),
                          const SizedBox(height: 4),
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              const Text('Paying Now:', style: TextStyle(fontSize: 12, color: Colors.teal)),
                              Text('-₹${payingAmount.toStringAsFixed(2)}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: Colors.teal)),
                            ],
                          ),
                          const Divider(height: 10),
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text(
                                remainingDue <= 0.01 ? '✓ Khata Cleared (Chukta):' : 'Remaining Due (Baki):',
                                style: TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.bold,
                                  color: remainingDue <= 0.01 ? Colors.green.shade900 : Colors.red.shade900,
                                ),
                              ),
                              Text(
                                '₹${remainingDue.abs().toStringAsFixed(2)}${remainingDue < -0.01 ? ' (Advance)' : ''}',
                                style: TextStyle(
                                  fontSize: 16,
                                  fontWeight: FontWeight.bold,
                                  color: remainingDue <= 0.01 ? Colors.green.shade900 : Colors.red.shade900,
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 12),

                    // Payment Note Field
                    const Text('Payment Note / Mode (Optional)', style: TextStyle(fontSize: 12, color: Colors.grey)),
                    const SizedBox(height: 4),
                    TextField(
                      controller: noteController,
                      decoration: InputDecoration(
                        hintText: 'e.g. Cash, GPay, PhonePe, Partial settlement',
                        border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                        isDense: true,
                      ),
                    ),
                    const SizedBox(height: 18),

                    // Confirm Save Payment Button
                    SizedBox(
                      width: double.infinity,
                      height: 48,
                      child: ElevatedButton.icon(
                        style: ElevatedButton.styleFrom(
                          backgroundColor: Colors.teal.shade800,
                          foregroundColor: Colors.white,
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                        ),
                        icon: const Icon(Icons.check_circle, size: 20),
                        label: const Text(
                          'SAVE PAYMENT (JAMA KAREIN)',
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
                        ),
                        onPressed: () async {
                          if (payingAmount <= 0) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(content: Text('Please enter a valid amount greater than 0!'), backgroundColor: Colors.red),
                            );
                            return;
                          }

                          await DatabaseHelper.instance.recordKhataPayment(
                            customerName: customer.customerName,
                            customerPhone: customer.customerPhone,
                            amount: payingAmount,
                            note: noteController.text.trim(),
                          );

                          if (!ctx.mounted || !mounted) return;
                          Navigator.pop(ctx);
                          ScaffoldMessenger.of(context).showSnackBar(
                            SnackBar(
                              content: Text('✓ ₹${payingAmount.toStringAsFixed(2)} received from ${customer.customerName}!'),
                              backgroundColor: Colors.green,
                            ),
                          );
                          _loadKhataData();
                        },
                      ),
                    ),
                  ],
                ),
              ),
            );
          },
        );
      },
    );
  }

  // Detailed Khata Ledger Statement BottomSheet
  Future<void> _showCustomerStatement(KhataCustomerSummary customer) async {
    final entries = await DatabaseHelper.instance.getKhataEntriesForCustomer(
      customer.customerName,
      customer.customerPhone,
    );

    if (!mounted) return;

    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) {
        return DraggableScrollableSheet(
          initialChildSize: 0.75,
          minChildSize: 0.5,
          maxChildSize: 0.95,
          expand: false,
          builder: (_, scrollController) {
            return Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                children: [
                  // Header
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            customer.customerName,
                            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 18),
                          ),
                          Text(
                            customer.customerPhone.isNotEmpty ? customer.customerPhone : 'No Phone Number',
                            style: const TextStyle(fontSize: 12, color: Colors.grey),
                          ),
                        ],
                      ),
                      IconButton(
                        icon: const Icon(Icons.close),
                        onPressed: () => Navigator.pop(ctx),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),

                  // Balance Card & Actions
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: customer.balance > 0 ? Colors.red.shade50 : Colors.green.shade50,
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(
                        color: customer.balance > 0 ? Colors.red.shade300 : Colors.green.shade300,
                      ),
                    ),
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('Outstanding Balance:', style: TextStyle(fontSize: 11, color: Colors.black54)),
                            Text(
                              '₹${customer.balance.toStringAsFixed(2)}',
                              style: TextStyle(
                                fontSize: 20,
                                fontWeight: FontWeight.bold,
                                color: customer.balance > 0 ? Colors.red.shade900 : Colors.green.shade900,
                              ),
                            ),
                          ],
                        ),
                        Row(
                          children: [
                            IconButton(
                              icon: const Icon(Icons.share, color: Color(0xFF25D366)),
                              tooltip: 'Send WhatsApp Reminder',
                              onPressed: () {
                                _sendWhatsAppReminder(customer);
                              },
                            ),
                            ElevatedButton.icon(
                              style: ElevatedButton.styleFrom(
                                backgroundColor: Colors.teal.shade700,
                                foregroundColor: Colors.white,
                                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                              ),
                              icon: const Icon(Icons.add_circle, size: 16),
                              label: const Text('Jama / Pay', style: TextStyle(fontSize: 12)),
                              onPressed: () {
                                Navigator.pop(ctx);
                                _showReceivePaymentDialog(customer);
                              },
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 12),

                  const Align(
                    alignment: Alignment.centerLeft,
                    child: Text('Transaction History (Hisab Kitab):', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                  ),
                  const SizedBox(height: 6),

                  // Entries List
                  Expanded(
                    child: entries.isEmpty
                        ? const Center(child: Text('No transactions recorded yet'))
                        : ListView.separated(
                            controller: scrollController,
                            itemCount: entries.length,
                            separatorBuilder: (_, __) => const Divider(height: 1),
                            itemBuilder: (_, idx) {
                              final itm = entries[idx];
                              final isDebit = itm.type == 'GIVE'; // Udhar Diya
                              return ListTile(
                                dense: true,
                                leading: CircleAvatar(
                                  radius: 16,
                                  backgroundColor: isDebit ? Colors.red.shade100 : Colors.green.shade100,
                                  child: Icon(
                                    isDebit ? Icons.arrow_upward : Icons.arrow_downward,
                                    size: 16,
                                    color: isDebit ? Colors.red.shade900 : Colors.green.shade900,
                                  ),
                                ),
                                title: Text(
                                  isDebit ? 'Udhar Diya (Debit)' : 'Jama Kiya (Payment Received)',
                                  style: TextStyle(
                                    fontWeight: FontWeight.bold,
                                    fontSize: 13,
                                    color: isDebit ? Colors.red.shade900 : Colors.green.shade900,
                                  ),
                                ),
                                subtitle: Text(
                                  '${itm.date.substring(0, 10)}${itm.note.isNotEmpty ? ' • ${itm.note}' : ''}',
                                  style: const TextStyle(fontSize: 11),
                                ),
                                trailing: Text(
                                  '${isDebit ? '-' : '+'}₹${itm.amount.toStringAsFixed(2)}',
                                  style: TextStyle(
                                    fontWeight: FontWeight.bold,
                                    fontSize: 15,
                                    color: isDebit ? Colors.red.shade800 : Colors.green.shade800,
                                  ),
                                ),
                              );
                            },
                          ),
                  ),
                ],
              ),
            );
          },
        );
      },
    );
  }

  // Manual Add Khata Entry Dialog (Debit / Credit)
  Future<void> _showAddEntryDialog() async {
    final nameController = TextEditingController();
    final phoneController = TextEditingController();
    final amountController = TextEditingController();
    final noteController = TextEditingController();
    String type = 'GIVE'; // GIVE = Udhar diya, GOT = Jama mila

    await showDialog(
      context: context,
      builder: (ctx) {
        return StatefulBuilder(
          builder: (context, setDialogState) {
            return AlertDialog(
              title: const Text('Add Khata Entry', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
              content: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    SegmentedButton<String>(
                      segments: const [
                        ButtonSegment(value: 'GIVE', label: Text('Udhar Diya (-)')),
                        ButtonSegment(value: 'GOT', label: Text('Jama Mila (+)')),
                      ],
                      selected: {type},
                      onSelectionChanged: (val) => setDialogState(() => type = val.first),
                    ),
                    const SizedBox(height: 14),
                    TextField(
                      controller: nameController,
                      decoration: const InputDecoration(
                        labelText: 'Customer Name *',
                        prefixIcon: Icon(Icons.person),
                        border: OutlineInputBorder(),
                        isDense: true,
                      ),
                    ),
                    const SizedBox(height: 10),
                    TextField(
                      controller: phoneController,
                      keyboardType: TextInputType.phone,
                      decoration: const InputDecoration(
                        labelText: 'Mobile Number *',
                        prefixIcon: Icon(Icons.phone),
                        border: OutlineInputBorder(),
                        isDense: true,
                      ),
                    ),
                    const SizedBox(height: 10),
                    TextField(
                      controller: amountController,
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      decoration: const InputDecoration(
                        labelText: 'Amount (₹) *',
                        prefixText: '₹ ',
                        border: OutlineInputBorder(),
                        isDense: true,
                      ),
                    ),
                    const SizedBox(height: 10),
                    TextField(
                      controller: noteController,
                      decoration: const InputDecoration(
                        labelText: 'Note (Optional, e.g. Bill No / Goods)',
                        prefixIcon: Icon(Icons.note),
                        border: OutlineInputBorder(),
                        isDense: true,
                      ),
                    ),
                  ],
                ),
              ),
              actions: [
                TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
                FilledButton(
                  style: FilledButton.styleFrom(backgroundColor: Colors.teal.shade800),
                  onPressed: () async {
                    final name = nameController.text.trim();
                    final phone = phoneController.text.trim();
                    final amt = double.tryParse(amountController.text.trim()) ?? 0.0;

                    if (name.isEmpty) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(content: Text('Please enter customer name!'), backgroundColor: Colors.red),
                      );
                      return;
                    }
                    if (amt <= 0) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(content: Text('Please enter a valid amount!'), backgroundColor: Colors.red),
                      );
                      return;
                    }

                    await DatabaseHelper.instance.insertKhataEntry(
                      KhataEntry(
                        customerName: name,
                        customerPhone: phone,
                        amount: amt,
                        type: type,
                        note: noteController.text.trim(),
                      ),
                    );

                    if (!ctx.mounted || !mounted) return;
                    Navigator.pop(ctx);
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(content: Text('✓ Khata entry saved!'), backgroundColor: Colors.green),
                    );
                    _loadKhataData();
                  },
                  child: const Text('Save Entry'),
                ),
              ],
            );
          },
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final pendingCount = _allCustomers.where((c) => c.balance > 0.01).length;
    final clearedCount = _allCustomers.where((c) => c.balance <= 0.01).length;
    final displayedList = _filteredCustomers;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Customer Ledger (Khata Book)'),
        backgroundColor: Colors.teal.shade800,
        foregroundColor: Colors.white,
      ),
      body: Column(
        children: [
          // 1. Total Outstanding Market Udhar Banner
          Container(
            width: double.infinity,
            margin: const EdgeInsets.all(12),
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              gradient: LinearGradient(
                colors: [Colors.red.shade900, Colors.red.shade700],
              ),
              borderRadius: BorderRadius.circular(16),
              boxShadow: [
                BoxShadow(color: Colors.red.shade200, blurRadius: 6, offset: const Offset(0, 3)),
              ],
            ),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Total Market Udhar (Outstanding)', style: TextStyle(fontSize: 12, color: Colors.white70)),
                    const SizedBox(height: 4),
                    Text(
                      '₹${_totalMarketUdhar.toStringAsFixed(2)}',
                      style: const TextStyle(fontSize: 26, fontWeight: FontWeight.bold, color: Colors.white),
                    ),
                  ],
                ),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                  decoration: BoxDecoration(
                    color: Colors.white.withOpacity(0.2),
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Text(
                    '$pendingCount Customers Due',
                    style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Colors.white),
                  ),
                ),
              ],
            ),
          ),

          // 2. Search Customer Bar
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: TextField(
              controller: _searchController,
              decoration: InputDecoration(
                hintText: 'Search customer by name or phone...',
                prefixIcon: const Icon(Icons.search),
                suffixIcon: _searchQuery.isNotEmpty
                    ? IconButton(
                        icon: const Icon(Icons.clear),
                        onPressed: () {
                          setState(() {
                            _searchController.clear();
                            _searchQuery = '';
                          });
                        },
                      )
                    : null,
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                isDense: true,
                filled: true,
                fillColor: Colors.grey.shade50,
              ),
              onChanged: (val) {
                setState(() => _searchQuery = val);
              },
            ),
          ),
          const SizedBox(height: 8),

          // 3. Filter Tabs (Pending, All, Cleared)
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: Row(
              children: [
                _buildFilterTab('PENDING', 'Pending ($pendingCount)', Colors.red),
                const SizedBox(width: 6),
                _buildFilterTab('ALL', 'All (${_allCustomers.length})', Colors.teal),
                const SizedBox(width: 6),
                _buildFilterTab('CLEARED', 'Cleared ($clearedCount)', Colors.green),
              ],
            ),
          ),
          const SizedBox(height: 8),

          // 4. Customer Cards List
          Expanded(
            child: _isLoading
                ? const Center(child: CircularProgressIndicator())
                : displayedList.isEmpty
                    ? Center(
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Icon(Icons.menu_book, size: 54, color: Colors.grey.shade400),
                            const SizedBox(height: 10),
                            Text(
                              _searchQuery.isNotEmpty
                                  ? 'No customers found matching "$_searchQuery"'
                                  : 'No Khata entries found',
                              style: const TextStyle(color: Colors.grey),
                            ),
                          ],
                        ),
                      )
                    : ListView.separated(
                        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                        itemCount: displayedList.length,
                        separatorBuilder: (_, __) => const SizedBox(height: 8),
                        itemBuilder: (ctx, i) {
                          final cust = displayedList[i];
                          final hasPending = cust.balance > 0.01;

                          return Card(
                            elevation: 1.5,
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(12),
                              side: BorderSide(
                                color: hasPending ? Colors.red.shade200 : Colors.green.shade200,
                              ),
                            ),
                            child: InkWell(
                              borderRadius: BorderRadius.circular(12),
                              onTap: () => _showCustomerStatement(cust),
                              child: Padding(
                                padding: const EdgeInsets.all(12),
                                child: Column(
                                  children: [
                                    // Row 1: Name, Phone & Pending Balance
                                    Row(
                                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        // Left: Avatar & Name
                                        Expanded(
                                          child: Row(
                                            children: [
                                              CircleAvatar(
                                                backgroundColor: hasPending ? Colors.red.shade100 : Colors.green.shade100,
                                                foregroundColor: hasPending ? Colors.red.shade900 : Colors.green.shade900,
                                                child: Text(
                                                  cust.customerName.isNotEmpty ? cust.customerName[0].toUpperCase() : '?',
                                                  style: const TextStyle(fontWeight: FontWeight.bold),
                                                ),
                                              ),
                                              const SizedBox(width: 10),
                                              Expanded(
                                                child: Column(
                                                  crossAxisAlignment: CrossAxisAlignment.start,
                                                  children: [
                                                    Text(
                                                      cust.customerName,
                                                      style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                                                      maxLines: 1,
                                                      overflow: TextOverflow.ellipsis,
                                                    ),
                                                    const SizedBox(height: 2),
                                                    Text(
                                                      cust.customerPhone.isNotEmpty ? cust.customerPhone : 'No Phone Number',
                                                      style: TextStyle(fontSize: 12, color: Colors.grey.shade600),
                                                    ),
                                                  ],
                                                ),
                                              ),
                                            ],
                                          ),
                                        ),

                                        // Right: Pending Balance Badge
                                        Column(
                                          crossAxisAlignment: CrossAxisAlignment.end,
                                          children: [
                                            Text(
                                              '₹${cust.balance.toStringAsFixed(2)}',
                                              style: TextStyle(
                                                fontWeight: FontWeight.bold,
                                                fontSize: 18,
                                                color: hasPending ? Colors.red.shade900 : Colors.green.shade800,
                                              ),
                                            ),
                                            Container(
                                              padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                              decoration: BoxDecoration(
                                                color: hasPending ? Colors.red.shade50 : Colors.green.shade50,
                                                borderRadius: BorderRadius.circular(4),
                                                border: Border.all(
                                                  color: hasPending ? Colors.red.shade200 : Colors.green.shade200,
                                                ),
                                              ),
                                              child: Text(
                                                hasPending ? 'Pending Due (Baki)' : 'Cleared (Chukta)',
                                                style: TextStyle(
                                                  fontSize: 10,
                                                  fontWeight: FontWeight.bold,
                                                  color: hasPending ? Colors.red.shade900 : Colors.green.shade900,
                                                ),
                                              ),
                                            ),
                                          ],
                                        ),
                                      ],
                                    ),
                                    const Divider(height: 16),

                                    // Row 2: Action Buttons (Receive Payment & WhatsApp Reminder)
                                    Row(
                                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                      children: [
                                        Text(
                                          '${cust.entryCount} entries • Tap for statement',
                                          style: TextStyle(fontSize: 11, color: Colors.grey.shade600),
                                        ),
                                        Row(
                                          children: [
                                            // WhatsApp Reminder Button
                                            if (hasPending)
                                              OutlinedButton.icon(
                                                style: OutlinedButton.styleFrom(
                                                  foregroundColor: const Color(0xFF25D366),
                                                  side: const BorderSide(color: Color(0xFF25D366)),
                                                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                                                  visualDensity: VisualDensity.compact,
                                                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                                                ),
                                                icon: const Icon(Icons.share, size: 14),
                                                label: const Text('Reminder', style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold)),
                                                onPressed: () => _sendWhatsAppReminder(cust),
                                              ),
                                            const SizedBox(width: 8),

                                            // Jama / Pay Button
                                            ElevatedButton.icon(
                                              style: ElevatedButton.styleFrom(
                                                backgroundColor: Colors.teal.shade700,
                                                foregroundColor: Colors.white,
                                                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                                                visualDensity: VisualDensity.compact,
                                                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                                              ),
                                              icon: const Icon(Icons.account_balance_wallet, size: 14),
                                              label: const Text('💵 Jama', style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold)),
                                              onPressed: () => _showReceivePaymentDialog(cust),
                                            ),
                                          ],
                                        ),
                                      ],
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          );
                        },
                      ),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        icon: const Icon(Icons.add),
        label: const Text('+ New Entry'),
        backgroundColor: Colors.teal.shade800,
        foregroundColor: Colors.white,
        onPressed: _showAddEntryDialog,
      ),
    );
  }

  Widget _buildFilterTab(String key, String title, MaterialColor color) {
    final isSelected = _selectedFilter == key;
    return Expanded(
      child: InkWell(
        onTap: () => setState(() => _selectedFilter = key),
        borderRadius: BorderRadius.circular(8),
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 8),
          decoration: BoxDecoration(
            color: isSelected ? color.shade800 : Colors.grey.shade100,
            borderRadius: BorderRadius.circular(8),
            border: Border.all(
              color: isSelected ? color.shade900 : Colors.grey.shade300,
            ),
          ),
          child: Center(
            child: Text(
              title,
              style: TextStyle(
                fontSize: 11,
                fontWeight: FontWeight.bold,
                color: isSelected ? Colors.white : Colors.black87,
              ),
            ),
          ),
        ),
      ),
    );
  }
}
