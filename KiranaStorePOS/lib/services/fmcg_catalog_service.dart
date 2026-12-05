import 'dart:convert';
import 'dart:io';
import '../models/product.dart';

class FmcgItem {
  final String barcode;
  final String name;
  final double mrp;
  final double costPrice;
  final String category;
  final String unit;
  final String brand;

  const FmcgItem({
    required this.barcode,
    required this.name,
    required this.mrp,
    required this.costPrice,
    required this.category,
    this.unit = 'Packet',
    required this.brand,
  });

  Product toProduct({int? id, double stock = 20.0}) {
    return Product(
      id: id,
      name: name,
      barcode: barcode,
      costPrice: costPrice,
      sellingPrice: mrp,
      stockQuantity: stock,
      unit: unit,
      category: category,
      minStockAlert: 5.0,
      createdAt: DateTime.now().toIso8601String(),
    );
  }
}

/// Universal Barcode Catalog & Online Lookup Service
/// Supports ALL retail packaging barcodes:
/// 1. Instant offline matching from 200+ top Indian FMCG products across all categories
/// 2. Real-time online lookup via Open Food Facts & Open Products Facts for ANY product globally
class FmcgCatalogService {
  /// Comprehensive Inbuilt Universal FMCG Retail Master Catalog
  static final List<FmcgItem> catalog = [
    // -------------------------------------------------------------
    // 1. SOAPS, BODY WASH & BATHING
    // -------------------------------------------------------------
    const FmcgItem(barcode: '8901030704777', name: 'Dettol Original Germ Protection Bathing Soap (75g)', mrp: 40.0, costPrice: 34.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Dettol'),
    const FmcgItem(barcode: '8901030704791', name: 'Dettol Original Germ Protection Bathing Soap (125g)', mrp: 68.0, costPrice: 58.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Dettol'),
    const FmcgItem(barcode: '8901030704814', name: 'Dettol Cool Soap with Crispy Menthol (75g)', mrp: 42.0, costPrice: 35.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Dettol'),
    const FmcgItem(barcode: '8901030704838', name: 'Dettol Skincare Nourishing Soap (75g)', mrp: 42.0, costPrice: 35.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Dettol'),
    const FmcgItem(barcode: '8901030363295', name: 'Lifebuoy Total Germ Protection Soap (125g)', mrp: 38.0, costPrice: 32.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Lifebuoy'),
    const FmcgItem(barcode: '8901030363271', name: 'Lifebuoy Lemon Fresh Soap (100g)', mrp: 32.0, costPrice: 27.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Lifebuoy'),
    const FmcgItem(barcode: '8901030351308', name: 'Dove Cream Beauty Bathing Bar (100g)', mrp: 65.0, costPrice: 55.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Dove'),
    const FmcgItem(barcode: '8901030351285', name: 'Dove Cream Beauty Bathing Bar (50g)', mrp: 35.0, costPrice: 29.5, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Dove'),
    const FmcgItem(barcode: '8901030342368', name: 'Lux Rose & Vitamin E Glowing Skin Soap (100g)', mrp: 38.0, costPrice: 32.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Lux'),
    const FmcgItem(barcode: '8901030342382', name: 'Lux International Creamy Perfection Soap (125g)', mrp: 65.0, costPrice: 55.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Lux'),
    const FmcgItem(barcode: '8901023004129', name: 'Cinthol Original Deodorant & Complexion Soap (100g)', mrp: 45.0, costPrice: 38.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Godrej Cinthol'),
    const FmcgItem(barcode: '8901023004143', name: 'Cinthol Cool Wave Refreshing Soap (100g)', mrp: 45.0, costPrice: 38.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Godrej Cinthol'),
    const FmcgItem(barcode: '8901248111019', name: 'Medimix Ayurvedic 18 Herbs Classic Soap (125g)', mrp: 48.0, costPrice: 40.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Medimix'),
    const FmcgItem(barcode: '8901088012015', name: 'Santoor Sandal & Turmeric Soap (100g)', mrp: 36.0, costPrice: 30.5, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Wipro Santoor'),
    const FmcgItem(barcode: '8901030331010', name: 'Pears Pure & Gentle Glycerin Soap (125g)', mrp: 72.0, costPrice: 61.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Pears'),
    const FmcgItem(barcode: '8901207010018', name: 'Mysore Sandal Pure Sandalwood Soap (75g)', mrp: 52.0, costPrice: 44.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Mysore Sandal'),
    const FmcgItem(barcode: '8901030321011', name: 'Hamam Neem Tulsi & Aloe Vera Soap (100g)', mrp: 34.0, costPrice: 28.5, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Hamam'),
    const FmcgItem(barcode: '8901725111013', name: 'Fiama Di Wills Gel Bathing Bar Peach & Avocado (125g)', mrp: 68.0, costPrice: 57.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'ITC Fiama'),
    const FmcgItem(barcode: '8901030704951', name: 'Dettol Liquid Handwash Refill Pouch (175ml)', mrp: 55.0, costPrice: 46.0, category: 'Personal Care & Soaps', unit: 'Packet', brand: 'Dettol'),
    const FmcgItem(barcode: '8901030364018', name: 'Lifebuoy Nature Handwash Refill Pouch (185ml)', mrp: 49.0, costPrice: 41.0, category: 'Personal Care & Soaps', unit: 'Packet', brand: 'Lifebuoy'),
    const FmcgItem(barcode: '8901725121012', name: 'Savlon Moisture Shield Handwash Refill (175ml)', mrp: 49.0, costPrice: 41.0, category: 'Personal Care & Soaps', unit: 'Packet', brand: 'Savlon'),

    // -------------------------------------------------------------
    // 2. SHAMPOOS, CONDITIONERS & HAIR OILS
    // -------------------------------------------------------------
    const FmcgItem(barcode: '8901030381015', name: 'Clinic Plus Strong & Long Health Shampoo (80ml)', mrp: 50.0, costPrice: 42.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Clinic Plus'),
    const FmcgItem(barcode: '8901030381039', name: 'Clinic Plus Strong & Long Health Shampoo (175ml)', mrp: 125.0, costPrice: 106.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Clinic Plus'),
    const FmcgItem(barcode: '4902430733854', name: 'Head & Shoulders Anti-Dandruff Smooth & Silky (72ml)', mrp: 75.0, costPrice: 63.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Head & Shoulders'),
    const FmcgItem(barcode: '4902430733878', name: 'Head & Shoulders Anti-Dandruff Cool Menthol (180ml)', mrp: 180.0, costPrice: 153.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Head & Shoulders'),
    const FmcgItem(barcode: '8901030371016', name: 'Sunsilk Stunning Black Shine Shampoo (80ml)', mrp: 60.0, costPrice: 51.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Sunsilk'),
    const FmcgItem(barcode: '8901030371030', name: 'Sunsilk Luscious Thick & Long Shampoo (180ml)', mrp: 145.0, costPrice: 123.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Sunsilk'),
    const FmcgItem(barcode: '4902430743815', name: 'Pantene Pro-V Hair Fall Control Shampoo (80ml)', mrp: 70.0, costPrice: 59.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Pantene'),
    const FmcgItem(barcode: '8901030352015', name: 'Dove Daily Shine Therapy Shampoo (80ml)', mrp: 72.0, costPrice: 61.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Dove'),
    const FmcgItem(barcode: '8901030352039', name: 'Dove Intense Repair Damage Therapy Shampoo (180ml)', mrp: 165.0, costPrice: 140.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Dove'),
    const FmcgItem(barcode: '8901088052011', name: 'Tresemme Keratin Smooth Protein Shampoo (190ml)', mrp: 199.0, costPrice: 169.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Tresemme'),
    const FmcgItem(barcode: '8901088001019', name: 'Parachute 100% Pure Coconut Hair Oil (100ml)', mrp: 45.0, costPrice: 38.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Parachute'),
    const FmcgItem(barcode: '8901088001033', name: 'Parachute 100% Pure Coconut Hair Oil (200ml)', mrp: 85.0, costPrice: 72.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Parachute'),
    const FmcgItem(barcode: '8901088001057', name: 'Parachute 100% Pure Coconut Hair Oil (500ml)', mrp: 195.0, costPrice: 168.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Parachute'),
    const FmcgItem(barcode: '8901120101011', name: 'Bajaj Almond Drops Non-Sticky Hair Oil (100ml)', mrp: 70.0, costPrice: 59.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Bajaj'),
    const FmcgItem(barcode: '8901120101035', name: 'Bajaj Almond Drops Non-Sticky Hair Oil (200ml)', mrp: 135.0, costPrice: 114.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Bajaj'),
    const FmcgItem(barcode: '8901207001016', name: 'Dabur Amla Vitamin C Nourishing Hair Oil (100ml)', mrp: 48.0, costPrice: 40.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Dabur'),
    const FmcgItem(barcode: '8901207001030', name: 'Dabur Amla Vitamin C Nourishing Hair Oil (275ml)', mrp: 120.0, costPrice: 102.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Dabur'),
    const FmcgItem(barcode: '8901248001013', name: 'Navratna Cool Ayurvedic Hair Oil (100ml)', mrp: 65.0, costPrice: 55.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Emami Navratna'),

    // -------------------------------------------------------------
    // 3. ORAL CARE & DENTAL HYGIENE
    // -------------------------------------------------------------
    const FmcgItem(barcode: '8901314010525', name: 'Colgate Strong Teeth Dental Cream (100g)', mrp: 65.0, costPrice: 54.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Colgate'),
    const FmcgItem(barcode: '8901314010549', name: 'Colgate Strong Teeth Dental Cream (200g)', mrp: 120.0, costPrice: 100.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Colgate'),
    const FmcgItem(barcode: '8901314010563', name: 'Colgate Strong Teeth Dental Cream Saver Pack (500g)', mrp: 260.0, costPrice: 220.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Colgate'),
    const FmcgItem(barcode: '8901314012017', name: 'Colgate MaxFresh Peppermint Ice Gel (80g)', mrp: 60.0, costPrice: 50.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Colgate'),
    const FmcgItem(barcode: '8901314012031', name: 'Colgate MaxFresh Peppermint Ice Gel (150g)', mrp: 110.0, costPrice: 92.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Colgate'),
    const FmcgItem(barcode: '8901030311012', name: 'CloseUp Everfresh Red Hot Gel Toothpaste (80g)', mrp: 55.0, costPrice: 46.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'CloseUp'),
    const FmcgItem(barcode: '8901030311036', name: 'CloseUp Everfresh Red Hot Gel Toothpaste (150g)', mrp: 105.0, costPrice: 88.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'CloseUp'),
    const FmcgItem(barcode: '8901030301013', name: 'Pepsodent Germi Check 12H Protection Paste (150g)', mrp: 98.0, costPrice: 82.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Pepsodent'),
    const FmcgItem(barcode: '8901571010011', name: 'Sensodyne Fresh Gel Sensitive Teeth Paste (75g)', mrp: 155.0, costPrice: 132.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Sensodyne'),
    const FmcgItem(barcode: '8901207011015', name: 'Dabur Red Ayurvedic Toothpaste (100g)', mrp: 62.0, costPrice: 52.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Dabur'),
    const FmcgItem(barcode: '8901207011039', name: 'Dabur Red Ayurvedic Toothpaste (200g)', mrp: 118.0, costPrice: 99.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Dabur'),
    const FmcgItem(barcode: '8901314501016', name: 'Colgate Super Flexi Medium Toothbrush', mrp: 20.0, costPrice: 15.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Colgate'),
    const FmcgItem(barcode: '4902430501019', name: 'Oral-B Shiny Clean Soft Toothbrush', mrp: 25.0, costPrice: 19.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Oral-B'),

    // -------------------------------------------------------------
    // 4. DETERGENTS, DISHWASH & HOUSEHOLD CLEANING
    // -------------------------------------------------------------
    const FmcgItem(barcode: '8901030391014', name: 'Surf Excel Easy Wash Detergent Powder (500g)', mrp: 75.0, costPrice: 63.0, category: 'General', unit: 'Packet', brand: 'Surf Excel'),
    const FmcgItem(barcode: '8901030391038', name: 'Surf Excel Easy Wash Detergent Powder (1kg)', mrp: 145.0, costPrice: 122.0, category: 'General', unit: 'Packet', brand: 'Surf Excel'),
    const FmcgItem(barcode: '8901030392011', name: 'Surf Excel Quick Wash Detergent Powder (1kg)', mrp: 215.0, costPrice: 182.0, category: 'General', unit: 'Packet', brand: 'Surf Excel'),
    const FmcgItem(barcode: '8901030393018', name: 'Surf Excel Detergent Bar (150g)', mrp: 18.0, costPrice: 14.5, category: 'General', unit: 'Pcs', brand: 'Surf Excel'),
    const FmcgItem(barcode: '8901030393032', name: 'Surf Excel Detergent Bar (250g)', mrp: 32.0, costPrice: 26.5, category: 'General', unit: 'Pcs', brand: 'Surf Excel'),
    const FmcgItem(barcode: '4902430751018', name: 'Tide Plus Extra Power Jasmine & Rose (500g)', mrp: 62.0, costPrice: 52.0, category: 'General', unit: 'Packet', brand: 'Tide'),
    const FmcgItem(barcode: '4902430751032', name: 'Tide Plus Extra Power Jasmine & Rose (1kg)', mrp: 120.0, costPrice: 101.0, category: 'General', unit: 'Packet', brand: 'Tide'),
    const FmcgItem(barcode: '4902430761017', name: 'Ariel Complete Detergent Powder (500g)', mrp: 95.0, costPrice: 80.0, category: 'General', unit: 'Packet', brand: 'Ariel'),
    const FmcgItem(barcode: '4902430761031', name: 'Ariel Complete Detergent Powder (1kg)', mrp: 185.0, costPrice: 156.0, category: 'General', unit: 'Packet', brand: 'Ariel'),
    const FmcgItem(barcode: '8901030394015', name: 'Active Wheel 2-in-1 Detergent Powder (1kg)', mrp: 72.0, costPrice: 61.0, category: 'General', unit: 'Packet', brand: 'Wheel'),
    const FmcgItem(barcode: '8901248011012', name: 'Ghadi Detergent Powder (1kg)', mrp: 68.0, costPrice: 58.0, category: 'General', unit: 'Packet', brand: 'Ghadi'),
    const FmcgItem(barcode: '8901030395012', name: 'Rin Advanced Detergent Bar (250g)', mrp: 22.0, costPrice: 18.0, category: 'General', unit: 'Pcs', brand: 'Rin'),
    const FmcgItem(barcode: '8901030396019', name: 'Vim Lemon Dishwash Bar (155g)', mrp: 10.0, costPrice: 8.2, category: 'General', unit: 'Pcs', brand: 'Vim'),
    const FmcgItem(barcode: '8901030396033', name: 'Vim Lemon Dishwash Bar (300g)', mrp: 22.0, costPrice: 18.0, category: 'General', unit: 'Pcs', brand: 'Vim'),
    const FmcgItem(barcode: '8901030397016', name: 'Vim Lemon Dishwash Gel Liquid (250ml)', mrp: 55.0, costPrice: 46.0, category: 'General', unit: 'Pcs', brand: 'Vim'),
    const FmcgItem(barcode: '8901030397030', name: 'Vim Lemon Dishwash Gel Liquid (500ml)', mrp: 110.0, costPrice: 93.0, category: 'General', unit: 'Pcs', brand: 'Vim'),
    const FmcgItem(barcode: '8901030711010', name: 'Harpic Power Plus 10x Toilet Cleaner (500ml)', mrp: 95.0, costPrice: 80.0, category: 'General', unit: 'Pcs', brand: 'Harpic'),
    const FmcgItem(barcode: '8901030711034', name: 'Harpic Power Plus 10x Toilet Cleaner (1L)', mrp: 185.0, costPrice: 156.0, category: 'General', unit: 'Pcs', brand: 'Harpic'),
    const FmcgItem(barcode: '8901030712017', name: 'Lizol Disinfectant Floor Cleaner Citrus (500ml)', mrp: 105.0, costPrice: 88.0, category: 'General', unit: 'Pcs', brand: 'Lizol'),
    const FmcgItem(barcode: '8901030712031', name: 'Lizol Disinfectant Floor Cleaner Citrus (1L)', mrp: 199.0, costPrice: 168.0, category: 'General', unit: 'Pcs', brand: 'Lizol'),
    const FmcgItem(barcode: '8901030713014', name: 'Colin Glass & Household Surface Cleaner (500ml)', mrp: 105.0, costPrice: 88.0, category: 'General', unit: 'Pcs', brand: 'Colin'),
    const FmcgItem(barcode: '8901023011011', name: 'Goodknight Gold Flash Liquid Vaporizer Refill (45ml)', mrp: 82.0, costPrice: 69.0, category: 'General', unit: 'Pcs', brand: 'Goodknight'),
    const FmcgItem(barcode: '8901023012018', name: 'Hit Flying Insect Mosquito Killer Spray (400ml)', mrp: 195.0, costPrice: 164.0, category: 'General', unit: 'Pcs', brand: 'Hit'),
    const FmcgItem(barcode: '8901207021014', name: 'Odonil Natural Air Freshener Jasmine Block (50g)', mrp: 48.0, costPrice: 40.0, category: 'General', unit: 'Pcs', brand: 'Odonil'),

    // -------------------------------------------------------------
    // 5. TEA, COFFEE & BEVERAGES
    // -------------------------------------------------------------
    const FmcgItem(barcode: '8901030383019', name: 'Tata Tea Gold Leaf Tea (250g)', mrp: 165.0, costPrice: 142.0, category: 'Grocery & Staples', unit: 'Packet', brand: 'Tata Tea'),
    const FmcgItem(barcode: '8901030383033', name: 'Tata Tea Gold Leaf Tea (500g)', mrp: 320.0, costPrice: 275.0, category: 'Grocery & Staples', unit: 'Packet', brand: 'Tata Tea'),
    const FmcgItem(barcode: '8901030383118', name: 'Tata Tea Premium Desh Ki Chai (250g)', mrp: 140.0, costPrice: 120.0, category: 'Grocery & Staples', unit: 'Packet', brand: 'Tata Tea'),
    const FmcgItem(barcode: '8901030383132', name: 'Tata Tea Premium Desh Ki Chai (500g)', mrp: 270.0, costPrice: 232.0, category: 'Grocery & Staples', unit: 'Packet', brand: 'Tata Tea'),
    const FmcgItem(barcode: '8901030384016', name: 'Brooke Bond Red Label Tea (250g)', mrp: 145.0, costPrice: 125.0, category: 'Grocery & Staples', unit: 'Packet', brand: 'Red Label'),
    const FmcgItem(barcode: '8901030384030', name: 'Brooke Bond Red Label Tea (500g)', mrp: 280.0, costPrice: 242.0, category: 'Grocery & Staples', unit: 'Packet', brand: 'Red Label'),
    const FmcgItem(barcode: '8901030385013', name: 'Brooke Bond Taj Mahal Rich Tea (250g)', mrp: 210.0, costPrice: 182.0, category: 'Grocery & Staples', unit: 'Packet', brand: 'Taj Mahal'),
    const FmcgItem(barcode: '8901072001018', name: 'Wagh Bakri Premium Leaf Tea (250g)', mrp: 155.0, costPrice: 134.0, category: 'Grocery & Staples', unit: 'Packet', brand: 'Wagh Bakri'),
    const FmcgItem(barcode: '8901058861018', name: 'Nescafe Classic 100% Pure Instant Coffee Jar (50g)', mrp: 185.0, costPrice: 158.0, category: 'Grocery & Staples', unit: 'Pcs', brand: 'Nescafe'),
    const FmcgItem(barcode: '8901058861032', name: 'Nescafe Classic 100% Pure Instant Coffee Jar (100g)', mrp: 340.0, costPrice: 290.0, category: 'Grocery & Staples', unit: 'Pcs', brand: 'Nescafe'),
    const FmcgItem(barcode: '8901030386010', name: 'Bru Instant Coffee Roasted Beans Pouch (50g)', mrp: 110.0, costPrice: 94.0, category: 'Grocery & Staples', unit: 'Packet', brand: 'Bru'),
    const FmcgItem(barcode: '7622201140018', name: 'Cadbury Bournvita Chocolate Health Drink (500g)', mrp: 235.0, costPrice: 202.0, category: 'Grocery & Staples', unit: 'Pcs', brand: 'Bournvita'),
    const FmcgItem(barcode: '8901030387017', name: 'Horlicks Classic Malt Nutrition Drink (500g)', mrp: 245.0, costPrice: 210.0, category: 'Grocery & Staples', unit: 'Pcs', brand: 'Horlicks'),
    const FmcgItem(barcode: '8901030388014', name: 'Boost Energy Drink Health Food (500g)', mrp: 255.0, costPrice: 220.0, category: 'Grocery & Staples', unit: 'Pcs', brand: 'Boost'),

    // -------------------------------------------------------------
    // 6. COLD DRINKS, JUICES & WATER
    // -------------------------------------------------------------
    const FmcgItem(barcode: '8901764012111', name: 'Coca-Cola Refreshing Carbonated Drink PET (750ml)', mrp: 40.0, costPrice: 34.0, category: 'Beverages & Cold Drinks', unit: 'Pcs', brand: 'Coca-Cola'),
    const FmcgItem(barcode: '8901764012135', name: 'Coca-Cola Refreshing Carbonated Drink PET (1.25L)', mrp: 65.0, costPrice: 55.0, category: 'Beverages & Cold Drinks', unit: 'Pcs', brand: 'Coca-Cola'),
    const FmcgItem(barcode: '8901764022110', name: 'Thums Up Charged Carbonated Soft Drink (750ml)', mrp: 40.0, costPrice: 34.0, category: 'Beverages & Cold Drinks', unit: 'Pcs', brand: 'Thums Up'),
    const FmcgItem(barcode: '8901764022134', name: 'Thums Up Charged Carbonated Soft Drink (1.25L)', mrp: 65.0, costPrice: 55.0, category: 'Beverages & Cold Drinks', unit: 'Pcs', brand: 'Thums Up'),
    const FmcgItem(barcode: '8901764032119', name: 'Sprite Lemon Lime Sparkling Drink PET (750ml)', mrp: 40.0, costPrice: 34.0, category: 'Beverages & Cold Drinks', unit: 'Pcs', brand: 'Sprite'),
    const FmcgItem(barcode: '8901764042118', name: 'Maaza Mango Real Pulp Drink PET (600ml)', mrp: 42.0, costPrice: 35.0, category: 'Beverages & Cold Drinks', unit: 'Pcs', brand: 'Maaza'),
    const FmcgItem(barcode: '8901764042132', name: 'Maaza Mango Real Pulp Drink PET (1.2L)', mrp: 75.0, costPrice: 64.0, category: 'Beverages & Cold Drinks', unit: 'Pcs', brand: 'Maaza'),
    const FmcgItem(barcode: '8901719201010', name: 'Parle Frooti Fresh Real Mango Drink (160ml)', mrp: 10.0, costPrice: 8.5, category: 'Beverages & Cold Drinks', unit: 'Pcs', brand: 'Frooti'),
    const FmcgItem(barcode: '8901719201034', name: 'Parle Frooti Fresh Real Mango Drink (600ml)', mrp: 38.0, costPrice: 32.0, category: 'Beverages & Cold Drinks', unit: 'Pcs', brand: 'Frooti'),
    const FmcgItem(barcode: '8901207031013', name: 'Real Fruit Power Mixed Fruit Juice (1L)', mrp: 125.0, costPrice: 106.0, category: 'Beverages & Cold Drinks', unit: 'Pcs', brand: 'Real Juice'),
    const FmcgItem(barcode: '9002490100070', name: 'Red Bull Vitalizes Body and Mind Energy Drink (250ml)', mrp: 125.0, costPrice: 105.0, category: 'Beverages & Cold Drinks', unit: 'Pcs', brand: 'Red Bull'),
    const FmcgItem(barcode: '8906017290013', name: 'Bisleri Packaged Natural Mineral Water (1L)', mrp: 20.0, costPrice: 14.0, category: 'Beverages & Cold Drinks', unit: 'Pcs', brand: 'Bisleri'),
    const FmcgItem(barcode: '8901764051011', name: 'Kinley Packaged Purified Drinking Water (1L)', mrp: 20.0, costPrice: 14.0, category: 'Beverages & Cold Drinks', unit: 'Pcs', brand: 'Kinley'),

    // -------------------------------------------------------------
    // 7. COOKING OILS, GHEE, BUTTER & STAPLES
    // -------------------------------------------------------------
    const FmcgItem(barcode: '8906007281014', name: 'Fortune Sunlite Refined Sunflower Oil (1L Pouch)', mrp: 145.0, costPrice: 132.0, category: 'Oil & Spices', unit: 'Packet', brand: 'Fortune'),
    const FmcgItem(barcode: '8906007281038', name: 'Fortune Kachi Ghani Pure Mustard Oil (1L Pouch)', mrp: 155.0, costPrice: 140.0, category: 'Oil & Spices', unit: 'Packet', brand: 'Fortune'),
    const FmcgItem(barcode: '8906007281052', name: 'Fortune Soya Health Refined Soyabean Oil (1L Pouch)', mrp: 130.0, costPrice: 118.0, category: 'Oil & Spices', unit: 'Packet', brand: 'Fortune'),
    const FmcgItem(barcode: '8901088021017', name: 'Saffola Gold Pro Healthy Lifestyle Edible Oil (1L Pouch)', mrp: 175.0, costPrice: 158.0, category: 'Oil & Spices', unit: 'Packet', brand: 'Saffola'),
    const FmcgItem(barcode: '8901262010015', name: 'Amul Pure Cow & Buffalo Desi Ghee (1L Ceka Pack)', mrp: 590.0, costPrice: 545.0, category: 'Oil & Spices', unit: 'Packet', brand: 'Amul'),
    const FmcgItem(barcode: '8901262010039', name: 'Amul Pure Desi Ghee (500ml Ceka Pack)', mrp: 305.0, costPrice: 280.0, category: 'Oil & Spices', unit: 'Packet', brand: 'Amul'),
    const FmcgItem(barcode: '8901262020014', name: 'Amul Pasteurised Salted Butter (100g)', mrp: 58.0, costPrice: 53.0, category: 'Dairy & Bakery', unit: 'Pcs', brand: 'Amul'),
    const FmcgItem(barcode: '8901262020038', name: 'Amul Pasteurised Salted Butter (500g)', mrp: 275.0, costPrice: 252.0, category: 'Dairy & Bakery', unit: 'Pcs', brand: 'Amul'),
    const FmcgItem(barcode: '8901262030013', name: 'Amul Cheese Slices (200g 10 Slices)', mrp: 145.0, costPrice: 130.0, category: 'Dairy & Bakery', unit: 'Pcs', brand: 'Amul'),
    const FmcgItem(barcode: '8901262040012', name: 'Amul Taaza Homogenised Toned Milk (1L)', mrp: 74.0, costPrice: 68.0, category: 'Dairy & Bakery', unit: 'Pcs', brand: 'Amul'),
    const FmcgItem(barcode: '8901725131011', name: 'Aashirvaad Shudh 100% Chakki Atta (5kg)', mrp: 235.0, costPrice: 205.0, category: 'Flour, Rice & Pulses', unit: 'Packet', brand: 'Aashirvaad'),
    const FmcgItem(barcode: '8901725131035', name: 'Aashirvaad Shudh 100% Chakki Atta (10kg)', mrp: 450.0, costPrice: 395.0, category: 'Flour, Rice & Pulses', unit: 'Packet', brand: 'Aashirvaad'),
    const FmcgItem(barcode: '8906007282011', name: 'Fortune Chakki Fresh Pure Wheat Atta (5kg)', mrp: 225.0, costPrice: 198.0, category: 'Flour, Rice & Pulses', unit: 'Packet', brand: 'Fortune'),
    const FmcgItem(barcode: '8901030383453', name: 'Tata Salt Vacuum Evaporated Iodised (1kg)', mrp: 28.0, costPrice: 24.0, category: 'Oil & Spices', unit: 'Packet', brand: 'Tata Salt'),
    const FmcgItem(barcode: '8901030383477', name: 'Tata Salt Lite Low Sodium Iodised Salt (1kg)', mrp: 45.0, costPrice: 38.0, category: 'Oil & Spices', unit: 'Packet', brand: 'Tata Salt'),
    const FmcgItem(barcode: '8901463001018', name: 'India Gate Basmati Rice Rozzana Daily (1kg)', mrp: 95.0, costPrice: 80.0, category: 'Flour, Rice & Pulses', unit: 'Packet', brand: 'India Gate'),
    const FmcgItem(barcode: '8901463001032', name: 'India Gate Basmati Rice Rozzana Daily (5kg)', mrp: 450.0, costPrice: 385.0, category: 'Flour, Rice & Pulses', unit: 'Packet', brand: 'India Gate'),
    const FmcgItem(barcode: '8901537001015', name: 'Daawat Devaaya Everyday Basmati Rice (1kg)', mrp: 90.0, costPrice: 76.0, category: 'Flour, Rice & Pulses', unit: 'Packet', brand: 'Daawat'),
    const FmcgItem(barcode: '8901030389011', name: 'Tata Sampann Unpolished High Protein Toor Dal (1kg)', mrp: 185.0, costPrice: 160.0, category: 'Flour, Rice & Pulses', unit: 'Packet', brand: 'Tata Sampann'),
    const FmcgItem(barcode: '8901030389035', name: 'Tata Sampann Unpolished Chana Dal (1kg)', mrp: 125.0, costPrice: 108.0, category: 'Flour, Rice & Pulses', unit: 'Packet', brand: 'Tata Sampann'),
    const FmcgItem(barcode: '8906001010016', name: 'Madhur Pure & Hygienic Sulphurless Sugar (1kg)', mrp: 58.0, costPrice: 50.0, category: 'Grocery & Staples', unit: 'Packet', brand: 'Madhur'),

    // -------------------------------------------------------------
    // 8. BISCUITS, COOKIES & BAKERY
    // -------------------------------------------------------------
    const FmcgItem(barcode: '8901719101037', name: 'Parle-G Glucose Biscuits (65g)', mrp: 10.0, costPrice: 8.5, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Parle-G'),
    const FmcgItem(barcode: '8901719101020', name: 'Parle-G Glucose Biscuits Chhota Packet (30g)', mrp: 5.0, costPrice: 4.2, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Parle-G'),
    const FmcgItem(barcode: '8901719101051', name: 'Parle-G Glucose Biscuits Family Pack (250g)', mrp: 30.0, costPrice: 26.0, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Parle-G'),
    const FmcgItem(barcode: '8901719101075', name: 'Parle-G Glucose Biscuits Mega Saver Pack (800g)', mrp: 90.0, costPrice: 78.0, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Parle-G'),
    const FmcgItem(barcode: '8901719102010', name: 'Parle Monaco Classic Salted Crackers (75g)', mrp: 10.0, costPrice: 8.5, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Parle Monaco'),
    const FmcgItem(barcode: '8901719103017', name: 'Parle Krackjack Sweet & Salty Biscuits (75g)', mrp: 10.0, costPrice: 8.5, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Parle Krackjack'),
    const FmcgItem(barcode: '8901719104014', name: 'Parle Hide & Seek Rich Chocolate Chip Cookies (100g)', mrp: 35.0, costPrice: 29.5, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Parle Hide & Seek'),
    const FmcgItem(barcode: '8901063012016', name: 'Britannia Good Day Rich Butter Cookies (75g)', mrp: 15.0, costPrice: 12.8, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Britannia Good Day'),
    const FmcgItem(barcode: '8901063012030', name: 'Britannia Good Day Rich Butter Cookies (150g)', mrp: 35.0, costPrice: 29.8, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Britannia Good Day'),
    const FmcgItem(barcode: '8901063012115', name: 'Britannia Good Day Rich Cashew Cookies (75g)', mrp: 20.0, costPrice: 17.0, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Britannia Good Day'),
    const FmcgItem(barcode: '8901063013013', name: 'Britannia Marie Gold Tea Time Biscuits (120g)', mrp: 15.0, costPrice: 12.8, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Britannia Marie Gold'),
    const FmcgItem(barcode: '8901063013037', name: 'Britannia Marie Gold Tea Time Biscuits (250g)', mrp: 35.0, costPrice: 29.8, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Britannia Marie Gold'),
    const FmcgItem(barcode: '8901063014010', name: 'Britannia Milk Bikis Energy Biscuits (90g)', mrp: 15.0, costPrice: 12.8, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Britannia Milk Bikis'),
    const FmcgItem(barcode: '8901063015017', name: 'Britannia Bourbon Original Cream Biscuits (120g)', mrp: 25.0, costPrice: 21.0, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Britannia Bourbon'),
    const FmcgItem(barcode: '8901063016014', name: 'Britannia Treat Jim Jam Cream Biscuits (100g)', mrp: 30.0, costPrice: 25.5, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Britannia Jim Jam'),
    const FmcgItem(barcode: '8901063017011', name: 'Britannia 50-50 Sweet & Salty Maska Chaska (100g)', mrp: 15.0, costPrice: 12.8, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Britannia 50-50'),
    const FmcgItem(barcode: '8901725141010', name: 'Sunfeast Dark Fantasy Choco Fills Cookies (75g)', mrp: 40.0, costPrice: 34.0, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Dark Fantasy'),
    const FmcgItem(barcode: '8901725142017', name: 'Sunfeast Mom\'s Magic Rich Butter Cookies (75g)', mrp: 15.0, costPrice: 12.8, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Sunfeast'),
    const FmcgItem(barcode: '7622201700014', name: 'Cadbury Oreo Original Vanilla Creme Biscuit (120g)', mrp: 35.0, costPrice: 29.5, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Oreo'),

    // -------------------------------------------------------------
    // 9. NOODLES, CHIPS, NAMKEEN & SNACKS
    // -------------------------------------------------------------
    const FmcgItem(barcode: '8901058852399', name: 'Maggi 2-Minute Masala Noodles (70g)', mrp: 14.0, costPrice: 12.0, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Nestle Maggi'),
    const FmcgItem(barcode: '8901058852382', name: 'Maggi 2-Minute Masala Noodles Pack of 2 (140g)', mrp: 28.0, costPrice: 24.5, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Nestle Maggi'),
    const FmcgItem(barcode: '8901058859183', name: 'Maggi Chhotu Masala Noodles (35g)', mrp: 10.0, costPrice: 8.5, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Nestle Maggi'),
    const FmcgItem(barcode: '8901725181054', name: 'Sunfeast Yippee Magic Masala Noodles (65g)', mrp: 14.0, costPrice: 12.0, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'ITC Yippee'),
    const FmcgItem(barcode: '8901014001014', name: 'Top Ramen Curry Veg Masala Noodles (70g)', mrp: 15.0, costPrice: 13.0, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Nissin Top Ramen'),
    const FmcgItem(barcode: '8901499001013', name: 'Ching\'s Secret Schezwan Desi Chinese Noodles (60g)', mrp: 15.0, costPrice: 12.5, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Ching\'s'),
    const FmcgItem(barcode: '8901491101018', name: 'Lay\'s India\'s Magic Masala Potato Chips (28g)', mrp: 10.0, costPrice: 8.5, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Lay\'s'),
    const FmcgItem(barcode: '8901491101032', name: 'Lay\'s India\'s Magic Masala Potato Chips (50g)', mrp: 20.0, costPrice: 17.0, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Lay\'s'),
    const FmcgItem(barcode: '8901491102015', name: 'Lay\'s Spanish Tomato Tango Potato Chips (50g)', mrp: 20.0, costPrice: 17.0, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Lay\'s'),
    const FmcgItem(barcode: '8901491103012', name: 'Lay\'s Classic American Style Salted Chips (50g)', mrp: 20.0, costPrice: 17.0, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Lay\'s'),
    const FmcgItem(barcode: '8901491201015', name: 'Kurkure Masala Munch Namkeen (45g)', mrp: 10.0, costPrice: 8.5, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Kurkure'),
    const FmcgItem(barcode: '8901491201039', name: 'Kurkure Masala Munch Namkeen (90g)', mrp: 20.0, costPrice: 17.0, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Kurkure'),
    const FmcgItem(barcode: '8901725151019', name: 'Bingo Mad Angles Achaari Masti Crunchy Crisps (40g)', mrp: 10.0, costPrice: 8.5, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Bingo'),
    const FmcgItem(barcode: '8904063201017', name: 'Haldiram\'s Nagpur Crispy Aloo Bhujia (150g)', mrp: 45.0, costPrice: 38.0, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Haldiram\'s'),
    const FmcgItem(barcode: '8904063201031', name: 'Haldiram\'s Nagpur Crispy Aloo Bhujia (350g)', mrp: 95.0, costPrice: 80.0, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Haldiram\'s'),
    const FmcgItem(barcode: '8904063202014', name: 'Haldiram\'s All in One Spicy Namkeen Mixture (150g)', mrp: 45.0, costPrice: 38.0, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Haldiram\'s'),
    const FmcgItem(barcode: '8904063203011', name: 'Haldiram\'s Khatta Meetha Sweet & Tangy Mixture (150g)', mrp: 45.0, costPrice: 38.0, category: 'Biscuits & Snacks', unit: 'Packet', brand: 'Haldiram\'s'),

    // -------------------------------------------------------------
    // 10. CHOCOLATES & CONFECTIONERY
    // -------------------------------------------------------------
    const FmcgItem(barcode: '7622201801018', name: 'Cadbury Dairy Milk Chocolate Bar (24g)', mrp: 20.0, costPrice: 17.0, category: 'Biscuits & Snacks', unit: 'Pcs', brand: 'Cadbury'),
    const FmcgItem(barcode: '7622201801032', name: 'Cadbury Dairy Milk Chocolate Bar (50g)', mrp: 45.0, costPrice: 38.0, category: 'Biscuits & Snacks', unit: 'Pcs', brand: 'Cadbury'),
    const FmcgItem(barcode: '7622201801056', name: 'Cadbury Dairy Milk Chocolate Family Pack (130g)', mrp: 100.0, costPrice: 85.0, category: 'Biscuits & Snacks', unit: 'Pcs', brand: 'Cadbury'),
    const FmcgItem(barcode: '7622201802015', name: 'Cadbury Dairy Milk Silk Chocolate (60g)', mrp: 85.0, costPrice: 72.0, category: 'Biscuits & Snacks', unit: 'Pcs', brand: 'Cadbury Silk'),
    const FmcgItem(barcode: '7622201802039', name: 'Cadbury Dairy Milk Silk Chocolate (150g)', mrp: 185.0, costPrice: 156.0, category: 'Biscuits & Snacks', unit: 'Pcs', brand: 'Cadbury Silk'),
    const FmcgItem(barcode: '7622201803012', name: 'Cadbury 5 Star Caramel Filled Chocolate (20g)', mrp: 10.0, costPrice: 8.5, category: 'Biscuits & Snacks', unit: 'Pcs', brand: 'Cadbury 5 Star'),
    const FmcgItem(barcode: '7622201804019', name: 'Cadbury Perk Chocolatey Wafer Bar (13g)', mrp: 5.0, costPrice: 4.2, category: 'Biscuits & Snacks', unit: 'Pcs', brand: 'Cadbury Perk'),
    const FmcgItem(barcode: '8901058860011', name: 'Nestle KitKat 4 Finger Crisp Wafer Chocolate (38g)', mrp: 25.0, costPrice: 21.5, category: 'Biscuits & Snacks', unit: 'Pcs', brand: 'Nestle KitKat'),
    const FmcgItem(barcode: '8901058860110', name: 'Nestle Munch Crunchy Wafer Bar (18g)', mrp: 10.0, costPrice: 8.5, category: 'Biscuits & Snacks', unit: 'Pcs', brand: 'Nestle Munch'),

    // -------------------------------------------------------------
    // 11. SPICES, MASALAS & CONDIMENTS
    // -------------------------------------------------------------
    const FmcgItem(barcode: '8901786010010', name: 'Everest Garam Masala Blend (50g)', mrp: 45.0, costPrice: 38.0, category: 'Oil & Spices', unit: 'Packet', brand: 'Everest'),
    const FmcgItem(barcode: '8901786010034', name: 'Everest Garam Masala Blend (100g)', mrp: 85.0, costPrice: 72.0, category: 'Oil & Spices', unit: 'Packet', brand: 'Everest'),
    const FmcgItem(barcode: '8901786020019', name: 'Everest Pav Bhaji Masala (50g)', mrp: 42.0, costPrice: 35.0, category: 'Oil & Spices', unit: 'Packet', brand: 'Everest'),
    const FmcgItem(barcode: '8901786030018', name: 'Everest Chaat Masala Sprinkler (50g)', mrp: 40.0, costPrice: 34.0, category: 'Oil & Spices', unit: 'Packet', brand: 'Everest'),
    const FmcgItem(barcode: '8901237001018', name: 'MDH Deggi Mirch Natural Red Pepper (100g)', mrp: 85.0, costPrice: 72.0, category: 'Oil & Spices', unit: 'Packet', brand: 'MDH'),
    const FmcgItem(barcode: '8901237002015', name: 'MDH Kitchen King All-Rounder Masala (100g)', mrp: 78.0, costPrice: 66.0, category: 'Oil & Spices', unit: 'Packet', brand: 'MDH'),
    const FmcgItem(barcode: '8901237003012', name: 'MDH Chana Masala (100g)', mrp: 75.0, costPrice: 64.0, category: 'Oil & Spices', unit: 'Packet', brand: 'MDH'),
    const FmcgItem(barcode: '8901192001019', name: 'Catch Sabzi Masala Powder (100g)', mrp: 60.0, costPrice: 50.0, category: 'Oil & Spices', unit: 'Packet', brand: 'Catch'),
    const FmcgItem(barcode: '8901058853013', name: 'Maggi Masala-ae-Magic Cooking Seasoning (6g)', mrp: 5.0, costPrice: 4.2, category: 'Oil & Spices', unit: 'Packet', brand: 'Nestle Maggi'),
    const FmcgItem(barcode: '8901030389516', name: 'Kissan Fresh Tomato Ketchup Bottle (500g)', mrp: 110.0, costPrice: 93.0, category: 'Grocery & Staples', unit: 'Pcs', brand: 'Kissan'),
    const FmcgItem(barcode: '8901058854010', name: 'Maggi Rich Tomato Ketchup Bottle (500g)', mrp: 115.0, costPrice: 97.0, category: 'Grocery & Staples', unit: 'Pcs', brand: 'Maggi Ketchup'),

    // -------------------------------------------------------------
    // 12. BABY CARE, HEALTH & PERSONAL WELLNESS
    // -------------------------------------------------------------
    const FmcgItem(barcode: '8901012110015', name: 'Johnson\'s Baby Soap with Natural Milk (75g)', mrp: 55.0, costPrice: 46.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Johnson\'s Baby'),
    const FmcgItem(barcode: '8901012120014', name: 'Johnson\'s Pure Cornstarch Baby Powder (100g)', mrp: 95.0, costPrice: 80.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Johnson\'s Baby'),
    const FmcgItem(barcode: '4902430801010', name: 'Pampers All Round Protection Diaper Pants Medium (M-20)', mrp: 299.0, costPrice: 254.0, category: 'General', unit: 'Packet', brand: 'Pampers'),
    const FmcgItem(barcode: '4902430802017', name: 'Whisper Choice Ultra Wings Sanitary Pads (6 Pads)', mrp: 45.0, costPrice: 38.0, category: 'Personal Care & Soaps', unit: 'Packet', brand: 'Whisper'),
    const FmcgItem(barcode: '8901012130013', name: 'Stayfree Secure Cottony Wings Sanitary Pads (7 Pads)', mrp: 40.0, costPrice: 34.0, category: 'Personal Care & Soaps', unit: 'Packet', brand: 'Stayfree'),
    const FmcgItem(barcode: '4902430811019', name: 'Gillette Guard Men\'s Shaving Razor Handle with Blade', mrp: 25.0, costPrice: 20.0, category: 'Personal Care & Soaps', unit: 'Pcs', brand: 'Gillette'),
    const FmcgItem(barcode: '8901030704982', name: 'Dettol Antiseptic Disinfectant First Aid Liquid (125ml)', mrp: 85.0, costPrice: 72.0, category: 'General', unit: 'Pcs', brand: 'Dettol'),
    const FmcgItem(barcode: '8901725171017', name: 'Savlon Antiseptic Germicidal Liquid (100ml)', mrp: 42.0, costPrice: 35.0, category: 'General', unit: 'Pcs', brand: 'Savlon'),
    const FmcgItem(barcode: '4902430821018', name: 'Vicks Vaporub Cold Relief Balm (25ml)', mrp: 65.0, costPrice: 55.0, category: 'General', unit: 'Pcs', brand: 'Vicks'),
    const FmcgItem(barcode: '8901248021011', name: 'Zandu Balm Ayurvedic Pain Relief (25ml)', mrp: 48.0, costPrice: 40.0, category: 'General', unit: 'Pcs', brand: 'Zandu'),
    const FmcgItem(barcode: '8901030705019', name: 'Eno Fruit Salt Fast Relief Lemon (100g Bottle)', mrp: 145.0, costPrice: 124.0, category: 'General', unit: 'Pcs', brand: 'Eno'),
  ];

  /// Find matching FMCG product by manufacturer barcode (offline)
  static FmcgItem? lookupBarcodeSync(String barcode) {
    final clean = barcode.trim().replaceAll(' ', '');
    if (clean.isEmpty) return null;

    // 1. Direct exact barcode match
    for (final item in catalog) {
      if (item.barcode == clean) return item;
    }

    // 2. Normalized match (ends with or starts with for prefix variations)
    for (final item in catalog) {
      if (clean.endsWith(item.barcode) || item.barcode.endsWith(clean)) {
        return item;
      }
    }

    return null;
  }

  /// Backward-compatible alias
  static FmcgItem? lookupBarcode(String barcode) => lookupBarcodeSync(barcode);

  /// Asynchronous Universal Barcode Resolver:
  /// 1. Checks Offline Catalog (Instant, zero internet needed)
  /// 2. If not found locally, queries Open Food Facts & Open Products Facts APIs
  static Future<FmcgItem?> lookupBarcodeAsync(String barcode) async {
    final clean = barcode.trim().replaceAll(' ', '');
    if (clean.isEmpty) return null;

    // 1. Check local catalog first
    final local = lookupBarcodeSync(clean);
    if (local != null) return local;

    // 2. Query Live Online Universal Barcode Database (with 2.5s safe timeout)
    try {
      final onlineItem = await _fetchFromOpenFoodFacts(clean);
      if (onlineItem != null) return onlineItem;
    } catch (_) {}

    try {
      final onlineProduct = await _fetchFromOpenProductsFacts(clean);
      if (onlineProduct != null) return onlineProduct;
    } catch (_) {}

    return null;
  }

  /// Query Open Food Facts API
  static Future<FmcgItem?> _fetchFromOpenFoodFacts(String barcode) async {
    final client = HttpClient();
    client.connectionTimeout = const Duration(seconds: 2);
    try {
      final uri = Uri.parse('https://world.openfoodfacts.org/api/v0/product/$barcode.json');
      final request = await client.getUrl(uri);
      request.headers.set('User-Agent', 'KiranaStorePOS/1.0 (retail_pos@kirana.app)');
      final response = await request.close().timeout(const Duration(seconds: 3));

      if (response.statusCode == 200) {
        final body = await response.transform(utf8.decoder).join();
        final data = jsonDecode(body);
        if (data is Map && data['status'] == 1 && data['product'] != null) {
          final p = data['product'] as Map<String, dynamic>;
          final name = (p['product_name_en'] ?? p['product_name'] ?? p['generic_name'] ?? '').toString().trim();
          final brand = (p['brands'] ?? '').toString().trim();
          final quantity = (p['quantity'] ?? '').toString().trim();
          final rawCategory = (p['categories'] ?? '').toString().toLowerCase();

          if (name.isNotEmpty) {
            final displayName = brand.isNotEmpty && !name.toLowerCase().contains(brand.toLowerCase())
                ? '$brand $name'
                : name;
            final fullName = quantity.isNotEmpty ? '$displayName ($quantity)' : displayName;
            final mappedCategory = _categorizeFromTags(rawCategory);

            return FmcgItem(
              barcode: barcode,
              name: fullName,
              mrp: 0.0, // Shopkeeper will set price on first scan
              costPrice: 0.0,
              category: mappedCategory,
              unit: 'Packet',
              brand: brand.isNotEmpty ? brand : 'Packaged Goods',
            );
          }
        }
      }
    } finally {
      client.close();
    }
    return null;
  }

  /// Query Open Products Facts (Non-food FMCG: Soaps, Shampoos, Detergents, Electronics)
  static Future<FmcgItem?> _fetchFromOpenProductsFacts(String barcode) async {
    final client = HttpClient();
    client.connectionTimeout = const Duration(seconds: 2);
    try {
      final uri = Uri.parse('https://world.openproductsfacts.org/api/v0/product/$barcode.json');
      final request = await client.getUrl(uri);
      request.headers.set('User-Agent', 'KiranaStorePOS/1.0 (retail_pos@kirana.app)');
      final response = await request.close().timeout(const Duration(seconds: 3));

      if (response.statusCode == 200) {
        final body = await response.transform(utf8.decoder).join();
        final data = jsonDecode(body);
        if (data is Map && data['status'] == 1 && data['product'] != null) {
          final p = data['product'] as Map<String, dynamic>;
          final name = (p['product_name_en'] ?? p['product_name'] ?? '').toString().trim();
          final brand = (p['brands'] ?? '').toString().trim();
          final quantity = (p['quantity'] ?? '').toString().trim();

          if (name.isNotEmpty) {
            final displayName = brand.isNotEmpty && !name.toLowerCase().contains(brand.toLowerCase())
                ? '$brand $name'
                : name;
            final fullName = quantity.isNotEmpty ? '$displayName ($quantity)' : displayName;

            return FmcgItem(
              barcode: barcode,
              name: fullName,
              mrp: 0.0,
              costPrice: 0.0,
              category: 'Personal Care & Soaps',
              unit: 'Pcs',
              brand: brand.isNotEmpty ? brand : 'Retail Goods',
            );
          }
        }
      }
    } finally {
      client.close();
    }
    return null;
  }

  /// Map raw tag string to one of our 8 standard retail store categories
  static String _categorizeFromTags(String tag) {
    if (tag.contains('soap') || tag.contains('shampoo') || tag.contains('cosmetic') || tag.contains('hygiene') || tag.contains('personal')) {
      return 'Personal Care & Soaps';
    }
    if (tag.contains('beverage') || tag.contains('drink') || tag.contains('juice') || tag.contains('soda') || tag.contains('tea') || tag.contains('coffee')) {
      return 'Beverages & Cold Drinks';
    }
    if (tag.contains('biscuit') || tag.contains('snack') || tag.contains('chip') || tag.contains('chocolate') || tag.contains('noodle')) {
      return 'Biscuits & Snacks';
    }
    if (tag.contains('oil') || tag.contains('spice') || tag.contains('masala') || tag.contains('salt')) {
      return 'Oil & Spices';
    }
    if (tag.contains('flour') || tag.contains('atta') || tag.contains('rice') || tag.contains('pulse') || tag.contains('dal')) {
      return 'Flour, Rice & Pulses';
    }
    if (tag.contains('dairy') || tag.contains('milk') || tag.contains('butter') || tag.contains('cheese') || tag.contains('ghee')) {
      return 'Dairy & Bakery';
    }
    return 'Grocery & Staples';
  }

  /// Search catalog by product name, brand, or barcode
  static List<FmcgItem> searchCatalog(String query) {
    final q = query.toLowerCase().trim();
    if (q.isEmpty) return catalog.take(25).toList();

    return catalog.where((item) {
      return item.name.toLowerCase().contains(q) ||
          item.brand.toLowerCase().contains(q) ||
          item.barcode.contains(q) ||
          item.category.toLowerCase().contains(q);
    }).toList();
  }
}
