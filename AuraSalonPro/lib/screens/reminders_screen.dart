import 'package:flutter/material.dart';
import '../models/salon_models.dart';
import '../services/salon_repository.dart';
import '../theme/app_theme.dart';

class RemindersScreen extends StatefulWidget {
  final SalonRepository repo;
  final int initialTab;
  const RemindersScreen({super.key, required this.repo, this.initialTab = 0});

  @override
  State<RemindersScreen> createState() => _RemindersScreenState();
}

class _RemindersScreenState extends State<RemindersScreen> with SingleTickerProviderStateMixin {
  late TabController _tabCtrl;
  bool _loading = true;
  List<ReminderItem> _dueToday = [];
  List<ReminderItem> _overdue = [];
  List<ReminderItem> _upcoming = [];
  List<ReminderItem> _sent = [];
  List<OfferCampaignModel> _offers = [];

  @override
  void initState() {
    super.initState();
    final isOwner = widget.repo.currentUser?.isOwner ?? false;
    _tabCtrl = TabController(length: isOwner ? 5 : 4, vsync: this, initialIndex: widget.initialTab.clamp(0, isOwner ? 4 : 3));
    _loadAll();
  }

  @override
  void dispose() {
    _tabCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadAll() async {
    setState(() => _loading = true);
    try {
      final results = await Future.wait([
        widget.repo.getReminders(bucket: 'due_today'),
        widget.repo.getReminders(bucket: 'overdue'),
        widget.repo.getReminders(bucket: 'upcoming'),
        widget.repo.getReminders(bucket: 'sent'),
      ]);
      List<OfferCampaignModel> offers = [];
      if (widget.repo.currentUser?.isOwner ?? false) {
        offers = await widget.repo.getOffers();
      }
      if (mounted) {
        setState(() {
          _dueToday = results[0];
          _overdue = results[1];
          _upcoming = results[2];
          _sent = results[3];
          _offers = offers;
          _loading = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openAndSendReminder(ReminderItem rem) async {
    final msgCtrl = TextEditingController(text: rem.messageText);
    final confirm = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (ctx) => Container(
        decoration: const BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.vertical(top: Radius.circular(26)),
        ),
        padding: EdgeInsets.fromLTRB(20, 16, 20, MediaQuery.of(ctx).viewInsets.bottom + 20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                CircleAvatar(
                  backgroundColor: AppColors.emeraldSoft,
                  child: const Icon(Icons.chat_rounded, color: AppColors.whatsapp),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(rem.customerName, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w900)),
                      Text('${rem.serviceName} • ${rem.reminderDays}d follow-up',
                          style: const TextStyle(fontSize: 12, color: AppColors.textMuted)),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 14),
            const Text('Pre-written WhatsApp Message (Editable):',
                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.textMuted)),
            const SizedBox(height: 6),
            TextField(
              controller: msgCtrl,
              maxLines: 4,
              decoration: const InputDecoration(),
            ),
            const SizedBox(height: 14),
            ElevatedButton.icon(
              style: ElevatedButton.styleFrom(backgroundColor: AppColors.whatsapp, padding: const EdgeInsets.symmetric(vertical: 15)),
              onPressed: () => Navigator.pop(ctx, true),
              icon: const Icon(Icons.send_rounded),
              label: const Text('Open Customer WhatsApp Chat'),
            ),
            const SizedBox(height: 6),
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancel'),
            ),
          ],
        ),
      ),
    );

    if (confirm == true && mounted) {
      final rawPhone = widget.repo.getRawCustomerPhoneForReminder(rem);
      await SalonRepository.openWhatsAppChat(context, rawPhone, msgCtrl.text);
      await widget.repo.markReminderSent(rem.id);
      await _loadAll();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('Reminder opened for ${rem.customerName} & marked as Sent!'),
            backgroundColor: AppColors.emerald,
          ),
        );
      }
    }
  }

  void _openOfferBuilder() {
    final titleCtrl = TextEditingController(text: 'VIP Monsoon Spa & Glow Offer');
    final discountCtrl = TextEditingController(text: '25% OFF');
    final msgCtrl = TextEditingController(
      text: 'Hi {customer_name}! Special VIP Offer at ${widget.repo.salon.name}: Enjoy 25% OFF on Aroma Spa & Hydra Facial this week! Reply YES to book.',
    );
    String audience = 'all';

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => Container(
          decoration: const BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.vertical(top: Radius.circular(26)),
          ),
          padding: EdgeInsets.fromLTRB(20, 16, 20, MediaQuery.of(ctx).viewInsets.bottom + 20),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text('Create Offer Broadcast',
                    style: TextStyle(fontSize: 19, fontWeight: FontWeight.w900, color: AppColors.textDark)),
                const SizedBox(height: 4),
                const Text('Semi-WhatsApp mode opens each customer chat pre-filled in 1-tap queue.',
                    style: TextStyle(fontSize: 12, color: AppColors.textMuted)),
                const SizedBox(height: 14),
                TextField(controller: titleCtrl, decoration: const InputDecoration(labelText: 'Campaign Title')),
                const SizedBox(height: 10),
                TextField(controller: discountCtrl, decoration: const InputDecoration(labelText: 'Offer Badge (e.g. 25% OFF)')),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  value: audience,
                  decoration: const InputDecoration(labelText: 'Target Customers'),
                  items: const [
                    DropdownMenuItem(value: 'all', child: Text('All Opted-in Salon Customers')),
                    DropdownMenuItem(value: 'inactive_30d', child: Text('Inactive Customers (30+ Days)')),
                  ],
                  onChanged: (v) => setModalState(() => audience = v ?? 'all'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: msgCtrl,
                  maxLines: 4,
                  decoration: const InputDecoration(
                    labelText: 'Message ({customer_name} auto-replaces)',
                  ),
                ),
                const SizedBox(height: 16),
                ElevatedButton.icon(
                  style: ElevatedButton.styleFrom(backgroundColor: AppColors.coral, padding: const EdgeInsets.symmetric(vertical: 15)),
                  onPressed: () async {
                    final created = await widget.repo.createOffer(
                      title: titleCtrl.text.trim(),
                      discountLabel: discountCtrl.text.trim(),
                      messageText: msgCtrl.text.trim(),
                      targetAudience: audience,
                    );
                    if (!ctx.mounted) return;
                    Navigator.pop(ctx);
                    await _loadAll();
                    final targets = created['targets'] as List<OfferTarget>;
                    final offerId = created['id'] as int;
                    if (mounted && targets.isNotEmpty) {
                      _launchOfferQueueDialog(offerId, titleCtrl.text, targets);
                    }
                  },
                  icon: const Icon(Icons.campaign_rounded),
                  label: const Text('Launch Semi-WhatsApp Offer Queue'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  void _launchOfferQueueDialog(int offerId, String title, List<OfferTarget> targets) {
    int idx = 0;
    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDlg) {
          final current = targets[idx];
          return AlertDialog(
            backgroundColor: Colors.white,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
            title: Text('Offer Queue (${idx + 1}/${targets.length})',
                style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 18)),
            content: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                LinearProgressIndicator(
                  value: (idx + 1) / targets.length,
                  backgroundColor: AppColors.coralSoft,
                  color: AppColors.coral,
                  borderRadius: BorderRadius.circular(8),
                ),
                const SizedBox(height: 12),
                Text(current.customerName, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
                Text(current.customerPhone, style: const TextStyle(fontSize: 12, color: AppColors.textMuted)),
                const SizedBox(height: 10),
                Container(
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(color: AppColors.surfaceSoft, borderRadius: BorderRadius.circular(12)),
                  child: Text(current.messageText, style: const TextStyle(fontSize: 12)),
                ),
              ],
            ),
            actions: [
              TextButton(
                onPressed: () {
                  if (idx + 1 < targets.length) {
                    setDlg(() => idx++);
                  } else {
                    Navigator.pop(ctx);
                  }
                },
                child: Text(idx + 1 < targets.length ? 'Skip Next' : 'Finish'),
              ),
              ElevatedButton.icon(
                style: ElevatedButton.styleFrom(backgroundColor: AppColors.whatsapp),
                onPressed: () async {
                  await SalonRepository.openWhatsAppChat(ctx, current.customerPhone, current.messageText);
                  await widget.repo.incrementOfferSent(offerId);
                  await _loadAll();
                  if (ctx.mounted) {
                    if (idx + 1 < targets.length) {
                      setDlg(() => idx++);
                    } else {
                      Navigator.pop(ctx);
                    }
                  }
                },
                icon: const Icon(Icons.chat_rounded, size: 18),
                label: const Text('Send & Next'),
              ),
            ],
          );
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isOwner = widget.repo.currentUser?.isOwner ?? false;
    return Scaffold(
      appBar: AppBar(
        title: const Text('WhatsApp Reminders Hub'),
        actions: [
          Container(
            margin: const EdgeInsets.only(right: 12),
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
            decoration: BoxDecoration(color: AppColors.emeraldSoft, borderRadius: BorderRadius.circular(20)),
            child: const Row(
              children: [
                Icon(Icons.chat_bubble_rounded, color: AppColors.whatsapp, size: 14),
                SizedBox(width: 4),
                Text('Semi-Auto', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: AppColors.whatsapp)),
              ],
            ),
          ),
        ],
        bottom: TabBar(
          controller: _tabCtrl,
          isScrollable: true,
          labelColor: AppColors.primary,
          unselectedLabelColor: AppColors.textMuted,
          indicatorColor: AppColors.primary,
          labelStyle: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13),
          tabs: [
            Tab(text: 'Due Today (${_dueToday.length})'),
            Tab(text: 'Overdue (${_overdue.length})'),
            Tab(text: 'Upcoming (${_upcoming.length})'),
            Tab(text: 'Sent (${_sent.length})'),
            if (isOwner) const Tab(text: 'Offer Blast'),
          ],
        ),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : TabBarView(
              controller: _tabCtrl,
              children: [
                _buildReminderList(_dueToday, 'No reminders due today — all caught up!', AppColors.amber),
                _buildReminderList(_overdue, 'No overdue reminders!', AppColors.rose),
                _buildReminderList(_upcoming, 'Upcoming reminders appear automatically after billing.', AppColors.sky),
                _buildReminderList(_sent, 'No reminders sent yet.', AppColors.emerald, isSentTab: true),
                if (isOwner) _buildOffersTab(),
              ],
            ),
    );
  }

  Widget _buildReminderList(List<ReminderItem> items, String emptyMsg, Color badgeColor, {bool isSentTab = false}) {
    if (items.isEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.notifications_none_rounded, size: 54, color: badgeColor.withOpacity(0.5)),
              const SizedBox(height: 10),
              Text(emptyMsg, textAlign: TextAlign.center, style: const TextStyle(color: AppColors.textMuted, fontWeight: FontWeight.w600)),
            ],
          ),
        ),
      );
    }

    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView.builder(
        padding: const EdgeInsets.all(16),
        itemCount: items.length,
        itemBuilder: (_, i) {
          final r = items[i];
          return Card(
            margin: const EdgeInsets.only(bottom: 12),
            child: InkWell(
              onTap: isSentTab ? null : () => _openAndSendReminder(r),
              borderRadius: BorderRadius.circular(20),
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        CircleAvatar(
                          backgroundColor: badgeColor.withOpacity(0.15),
                          child: Text(
                            r.customerName.isNotEmpty ? r.customerName[0].toUpperCase() : 'C',
                            style: TextStyle(fontWeight: FontWeight.w900, color: badgeColor),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(r.customerName, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
                              Text('${r.customerPhone} • Took ${r.serviceName}',
                                  style: const TextStyle(fontSize: 12, color: AppColors.textMuted)),
                            ],
                          ),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
                          decoration: BoxDecoration(color: badgeColor.withOpacity(0.14), borderRadius: BorderRadius.circular(12)),
                          child: Text(
                            isSentTab
                                ? 'Sent'
                                : (r.daysOverdue == 0
                                    ? 'Due Today'
                                    : (r.daysOverdue > 0 ? '${r.daysOverdue}d overdue' : 'In ${-r.daysOverdue}d')),
                            style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: badgeColor),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),
                    Container(
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(color: AppColors.surfaceSoft, borderRadius: BorderRadius.circular(12)),
                      child: Text(r.messageText, style: const TextStyle(fontSize: 12, color: AppColors.textDark)),
                    ),
                    if (!isSentTab) ...[
                      const SizedBox(height: 10),
                      Row(
                        children: [
                          Text('Due: ${r.dueDate}', style: const TextStyle(fontSize: 11, color: AppColors.textMuted, fontWeight: FontWeight.w600)),
                          const Spacer(),
                          TextButton(
                            onPressed: () async {
                              await widget.repo.skipReminder(r.id);
                              await _loadAll();
                            },
                            child: const Text('Skip', style: TextStyle(color: AppColors.textMuted)),
                          ),
                          const SizedBox(width: 6),
                          ElevatedButton.icon(
                            style: ElevatedButton.styleFrom(
                              backgroundColor: AppColors.whatsapp,
                              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
                            ),
                            onPressed: () => _openAndSendReminder(r),
                            icon: const Icon(Icons.chat_rounded, size: 16),
                            label: const Text('Send WhatsApp', style: TextStyle(fontSize: 12)),
                          ),
                        ],
                      ),
                    ],
                  ],
                ),
              ),
            ),
          );
        },
      ),
    );
  }

  Widget _buildOffersTab() {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Container(
          padding: const EdgeInsets.all(18),
          decoration: BoxDecoration(
            gradient: AppColors.warmOfferGradient,
            borderRadius: BorderRadius.circular(22),
          ),
          child: Row(
            children: [
              const Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Festival & VIP Offer Blast',
                        style: TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.w900)),
                    SizedBox(height: 4),
                    Text('Send promotional offers to all customers via 1-tap WhatsApp queue.',
                        style: TextStyle(color: Colors.white70, fontSize: 12)),
                  ],
                ),
              ),
              ElevatedButton.icon(
                style: ElevatedButton.styleFrom(backgroundColor: Colors.white, foregroundColor: AppColors.coral),
                onPressed: _openOfferBuilder,
                icon: const Icon(Icons.add_rounded),
                label: const Text('New Offer'),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        const Text('Recent Campaigns', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
        const SizedBox(height: 8),
        ..._offers.map(
          (o) => Card(
            margin: const EdgeInsets.only(bottom: 10),
            child: ListTile(
              leading: CircleAvatar(
                backgroundColor: AppColors.coralSoft,
                child: const Icon(Icons.local_offer_rounded, color: AppColors.coral),
              ),
              title: Text(o.title, style: const TextStyle(fontWeight: FontWeight.w800)),
              subtitle: Text('${o.discountLabel} • Sent ${o.sentCount}/${o.totalTargets} customers'),
              trailing: Chip(
                label: Text('${o.totalTargets > 0 ? ((o.sentCount / o.totalTargets) * 100).round() : 0}%',
                    style: const TextStyle(fontWeight: FontWeight.w800, color: AppColors.coral)),
                backgroundColor: AppColors.coralSoft,
              ),
            ),
          ),
        ),
      ],
    );
  }
}
