import 'package:flutter_test/flutter_test.dart';
import 'package:kirana_store_pos/main.dart';

void main() {
  testWidgets('App smoke test', (WidgetTester tester) async {
    await tester.pumpWidget(const KiranaStoreApp());
    expect(find.byType(KiranaStoreApp), findsOneWidget);
  });
}
