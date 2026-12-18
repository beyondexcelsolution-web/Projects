import 'dart:math';

class RateTier {
  final int tier;
  final int index;
  final int paise;
  final String label;
  final double margin;
  final String marginText;
  final double rate;
  final double profitPct;
  final double monthlyProfit;
  final bool isBelowMin;
  final bool isHidden;

  RateTier({
    required this.tier,
    required this.index,
    required this.paise,
    required this.label,
    required this.margin,
    required this.marginText,
    required this.rate,
    required this.profitPct,
    required this.monthlyProfit,
    required this.isBelowMin,
    required this.isHidden,
  });
}

class CupMetrics {
  final int? id;
  final String name;
  final String paperName;
  final double gsm;
  final int blankPcs;
  final double blankWeightKg;
  final double perPieceWeightKg;
  final double perPieceWeightGm;
  final double finishedCupWeightGm;
  final double bottomGrossWeightGm;
  final double bottomRateKg;
  final int productionPerDay;
  final int workingDaysMonth;
  final int monthlyProduction;
  final double blanksRequiredDayKg;
  final double blanksRequiredMonthKg;
  final double monthlyBottomRequiredKg;
  final double monthlyBottomInvestment;
  final double paperRateKg;
  final double gstRateKg;
  final double freightRateKg;
  final double totalLandedRateKg;
  final double monthlyBlankInvestment;
  final double paperBlankCost;
  final double gstCost;
  final double freightCost;
  final double blankCost;
  final double conversionCost;
  final double baseCost;
  final double roundedBaseCost;
  final List<double> allowedPricePresets;
  final double sellingRate;
  final double profitPerPiece;
  final double monthlyProfit;
  final double minSellingMargin;
  final double maxSellingMargin;
  final int minMarginPaise;
  final int maxMarginPaise;
  final int marginStepPaise;
  final double minAllowedRate;
  final String hiddenRateTiers;
  final double rawMaterialPct;
  final double conversionPct;
  final double profitPct;
  final List<RateTier> rateTiers;
  final int? paperId;
  final Map<String, dynamic> paper;
  final int? polybagId;
  final Map<String, dynamic> polybag;
  final bool hasPolybag;
  final int? cartonId;
  final Map<String, dynamic> carton;
  final List<Map<String, dynamic>> cupCartons;
  final bool hasCarton;
  final double packagingCostPerPiece;
  final int cartonCapacity;
  final String? notes;
  final String? savedDate;
  final int? savedCostingId;

  CupMetrics({
    required this.id,
    required this.name,
    required this.paperName,
    required this.gsm,
    required this.blankPcs,
    required this.blankWeightKg,
    required this.perPieceWeightKg,
    required this.perPieceWeightGm,
    required this.finishedCupWeightGm,
    required this.bottomGrossWeightGm,
    required this.bottomRateKg,
    required this.productionPerDay,
    required this.workingDaysMonth,
    required this.monthlyProduction,
    required this.blanksRequiredDayKg,
    required this.blanksRequiredMonthKg,
    required this.monthlyBottomRequiredKg,
    required this.monthlyBottomInvestment,
    required this.paperRateKg,
    required this.gstRateKg,
    required this.freightRateKg,
    required this.totalLandedRateKg,
    required this.monthlyBlankInvestment,
    required this.paperBlankCost,
    required this.gstCost,
    required this.freightCost,
    required this.blankCost,
    required this.conversionCost,
    required this.baseCost,
    required this.roundedBaseCost,
    required this.allowedPricePresets,
    required this.sellingRate,
    required this.profitPerPiece,
    required this.monthlyProfit,
    required this.minSellingMargin,
    required this.maxSellingMargin,
    required this.minMarginPaise,
    required this.maxMarginPaise,
    required this.marginStepPaise,
    required this.minAllowedRate,
    required this.hiddenRateTiers,
    required this.rawMaterialPct,
    required this.conversionPct,
    required this.profitPct,
    required this.rateTiers,
    required this.paperId,
    required this.paper,
    required this.polybagId,
    required this.polybag,
    required this.hasPolybag,
    required this.cartonId,
    required this.carton,
    required this.cupCartons,
    required this.hasCarton,
    required this.packagingCostPerPiece,
    required this.cartonCapacity,
    this.notes,
    this.savedDate,
    this.savedCostingId,
  });

  CupMetrics copyWithSellingRate(double newRate) {
    final sr = CostingEngine.roundTo(newRate, 3);
    final profitPc = CostingEngine.roundTo(sr - baseCost, 3);
    final mProfit = CostingEngine.roundTo(monthlyProduction * profitPc, 2);
    final rmPct = sr > 0 ? CostingEngine.roundTo((blankCost / sr) * 100.0, 1) : 0.0;
    final convPct = sr > 0 ? CostingEngine.roundTo((conversionCost / sr) * 100.0, 1) : 0.0;
    final profPct = sr > 0 ? CostingEngine.roundTo((profitPc / sr) * 100.0, 1) : 0.0;
    return CupMetrics(
      id: id,
      name: name,
      paperName: paperName,
      gsm: gsm,
      blankPcs: blankPcs,
      blankWeightKg: blankWeightKg,
      perPieceWeightKg: perPieceWeightKg,
      perPieceWeightGm: perPieceWeightGm,
      finishedCupWeightGm: finishedCupWeightGm,
      bottomGrossWeightGm: bottomGrossWeightGm,
      bottomRateKg: bottomRateKg,
      productionPerDay: productionPerDay,
      workingDaysMonth: workingDaysMonth,
      monthlyProduction: monthlyProduction,
      blanksRequiredDayKg: blanksRequiredDayKg,
      blanksRequiredMonthKg: blanksRequiredMonthKg,
      monthlyBottomRequiredKg: monthlyBottomRequiredKg,
      monthlyBottomInvestment: monthlyBottomInvestment,
      paperRateKg: paperRateKg,
      gstRateKg: gstRateKg,
      freightRateKg: freightRateKg,
      totalLandedRateKg: totalLandedRateKg,
      monthlyBlankInvestment: monthlyBlankInvestment,
      paperBlankCost: paperBlankCost,
      gstCost: gstCost,
      freightCost: freightCost,
      blankCost: blankCost,
      conversionCost: conversionCost,
      baseCost: baseCost,
      roundedBaseCost: roundedBaseCost,
      allowedPricePresets: allowedPricePresets,
      sellingRate: sr,
      profitPerPiece: profitPc,
      monthlyProfit: mProfit,
      minSellingMargin: minSellingMargin,
      maxSellingMargin: maxSellingMargin,
      minMarginPaise: minMarginPaise,
      maxMarginPaise: maxMarginPaise,
      marginStepPaise: marginStepPaise,
      minAllowedRate: minAllowedRate,
      hiddenRateTiers: hiddenRateTiers,
      rawMaterialPct: rmPct,
      conversionPct: convPct,
      profitPct: profPct,
      rateTiers: rateTiers,
      paperId: paperId,
      paper: paper,
      polybagId: polybagId,
      polybag: polybag,
      hasPolybag: hasPolybag,
      cartonId: cartonId,
      carton: carton,
      cupCartons: cupCartons,
      hasCarton: hasCarton,
      packagingCostPerPiece: packagingCostPerPiece,
      cartonCapacity: cartonCapacity,
      notes: notes,
      savedDate: savedDate,
      savedCostingId: savedCostingId,
    );
  }
}

class CostingEngine {
  static double roundTo(double val, int decimals) {
    if (val.isNaN || val.isInfinite) return 0.0;
    final factor = pow(10, decimals).toDouble();
    return (val * factor).roundToDouble() / factor;
  }

  /// Exact mirror of app.py round_up_half_paisa:
  /// 0.270 -> 0.270, 0.271..0.275 -> 0.275, 0.276..0.279 -> 0.280
  static double roundUpHalfPaisa(double val) {
    if (val <= 0 || val.isNaN || val.isInfinite) return 0.0;
    final milli = (val * 1000.0).round();
    final roundedMilli = ((milli + 4) ~/ 5) * 5;
    return roundTo(roundedMilli / 1000.0, 3);
  }

  static String formatPresetPrice(double p) {
    final s = p.toStringAsFixed(3);
    return s.endsWith('0') ? s.substring(0, s.length - 1) : s;
  }

  /// Format arbitrary small decimal cleanly without adding trailing zeros (e.g. 0.000654 -> '0.000654', 0.42 -> '0.42', 0 -> '0').
  static String formatCleanDecimal(double val, {int maxDecimals = 10}) {
    if (val.isNaN || val.isInfinite || val <= 0) return '0';
    var s = val.toStringAsFixed(maxDecimals);
    s = s.replaceFirst(RegExp(r'\.?0+$'), '');
    return s.isEmpty ? '0' : s;
  }

  static String formatIndianNumber(double val, {int decimals = 2}) {
    final neg = val < 0;
    final absVal = val.abs();
    final fixed = absVal.toStringAsFixed(decimals);
    final parts = fixed.split('.');
    final intPart = parts[0];
    final decPart = parts.length > 1 ? parts[1] : '';

    String formattedInt;
    if (intPart.length <= 3) {
      formattedInt = intPart;
    } else {
      final last3 = intPart.substring(intPart.length - 3);
      var rest = intPart.substring(0, intPart.length - 3);
      final chunks = <String>[];
      while (rest.length > 2) {
        chunks.insert(0, rest.substring(rest.length - 2));
        rest = rest.substring(0, rest.length - 2);
      }
      if (rest.isNotEmpty) chunks.insert(0, rest);
      formattedInt = '${chunks.join(',')},$last3';
    }
    final sign = neg ? '-' : '';
    return decimals > 0 ? '$sign$formattedInt.$decPart' : '$sign$formattedInt';
  }

  static String formatIndianInt(int val) {
    return formatIndianNumber(val.toDouble(), decimals: 0);
  }

  static List<double> buildAllowedPricePresets(
    double baseCost,
    double minSellingMargin,
    double maxSellingMargin,
  ) {
    final roundedBase = roundUpHalfPaisa(baseCost);
    final minM = max(0.005, roundUpHalfPaisa(minSellingMargin > 0 ? minSellingMargin : 0.010));
    final maxM = max(minM, roundUpHalfPaisa(maxSellingMargin > 0 ? maxSellingMargin : 0.090));

    final startMilli = ((roundedBase + minM) * 1000.0).round();
    final endMilli = ((roundedBase + maxM) * 1000.0).round();
    final presets = <double>[];
    var cur = startMilli;
    while (cur <= endMilli && presets.length < 25) {
      presets.add(roundTo(cur / 1000.0, 3));
      cur += 5;
    }
    if (presets.isEmpty) {
      presets.add(roundTo(roundedBase + 0.010, 3));
    }
    return presets;
  }

  static List<RateTier> buildRateTiers({
    required double baseCost,
    required int monthlyProduction,
    int minP = 1,
    int maxP = 9,
    int stepP = 1,
    double? minSellingMargin,
    List<String> hiddenTiersList = const [],
  }) {
    final lo = max(1, minP);
    final hi = max(lo, maxP);
    final st = max(1, stepP);

    final paiseValues = <int>[];
    for (var p = lo; p <= hi && paiseValues.length < 50; p += st) {
      paiseValues.add(p);
    }
    if (paiseValues.isEmpty) paiseValues.add(lo);

    final minSm = minSellingMargin ?? roundTo(lo * 0.010, 3);
    final hiddenSet = hiddenTiersList.map((e) => e.trim()).where((e) => e.isNotEmpty).toSet();

    final tiers = <RateTier>[];
    for (var i = 0; i < paiseValues.length; i++) {
      final pVal = paiseValues[i];
      final margin = roundTo(pVal * 0.010, 3);
      final rate = roundTo(baseCost + margin, 3);
      final mProfit = roundTo(monthlyProduction * margin, 2);
      final profPct = rate > 0 ? roundTo((margin / rate) * 100.0, 2) : 0.0;
      final isBelowMin = margin < (minSm - 0.0001);
      final isHidden = isBelowMin || hiddenSet.contains(pVal.toString());
      tiers.add(RateTier(
        tier: pVal,
        index: i + 1,
        paise: pVal,
        label: '${pVal}p',
        margin: margin,
        marginText: '+₹${margin.toStringAsFixed(3)}',
        rate: rate,
        profitPct: profPct,
        monthlyProfit: mProfit,
        isBelowMin: isBelowMin,
        isHidden: isHidden,
      ));
    }
    return tiers;
  }

  /// Exact mirror of app.py calculate_metrics()
  static CupMetrics calculateMetrics({
    required Map<String, dynamic> cup,
    Map<String, dynamic>? paperRow,
    Map<String, dynamic>? polybagRow,
    Map<String, dynamic>? cartonRow,
    List<Map<String, dynamic>> cupCartons = const [],
    double? customRate,
  }) {
    final paper = paperRow ??
        {
          'id': 1,
          'name': 'ITC Poly Coated 150 GSM',
          'gsm': _toDouble(cup['gsm'], 150.0),
          'paper_rate_kg': _toDouble(cup['paper_rate_kg'], 104.0),
          'gst_rate_kg': _toDouble(cup['gst_rate_kg'], 10.0),
          'freight_rate_kg': _toDouble(cup['freight_rate_kg'], 2.0),
        };

    final hasPolybag = polybagRow != null;
    final polybag = polybagRow ??
        {
          'id': null,
          'name': 'No Polybag Attached',
          'length': 6.0,
          'width': 18.0,
          'line_type': 'Single Line',
          'packing_qty': 50,
          'packet_qty': 100,
        };

    final hasCarton = cartonRow != null;
    final carton = cartonRow ??
        {
          'id': null,
          'name': 'No Carton Attached',
          'length': 15.0,
          'breadth': 16.0,
          'height': 23.0,
          'packing_qty': 4000,
          'capacity_pieces': 4000,
          'rate': 25.0,
        };

    final blankPcs = max(1, _toInt(cup['sample_pcs'], 50));
    final blankWeightKg = _toDouble(cup['sample_weight_kg'], 0.077);
    final perPieceWeightKg = blankWeightKg / blankPcs;
    final perPieceWeightGm = roundTo(perPieceWeightKg * 1000.0, 3);

    final finishedCupWeightGm = roundTo(_toDouble(cup['finished_cup_weight_gm'], 1.850), 3);
    final bottomGrossWeightGm = _toDouble(cup['bottom_gross_weight_gm'], 0.0);
    final bottomRateKg = roundTo(_toDouble(cup['bottom_rate_kg'], 0.0), 2);

    final productionPerDay = _toInt(cup['production_per_day'], 90000);
    final workingDays = _toInt(cup['working_days_month'], 25);
    final monthlyProduction = productionPerDay * workingDays;

    final blanksRequiredDayKg = roundTo((productionPerDay * perPieceWeightGm) / 1000.0, 2);
    final blanksRequiredMonthKg = roundTo(blanksRequiredDayKg * workingDays, 2);
    final monthlyBottomRequiredKg = roundTo((monthlyProduction * bottomGrossWeightGm) / 1000.0, 2);
    final monthlyBottomInvestment = roundTo(monthlyBottomRequiredKg * bottomRateKg, 2);

    final paperRate = roundTo(_toDouble(paper['paper_rate_kg'], _toDouble(cup['paper_rate_kg'], 104.0)), 2);
    final gstRate = roundTo(_toDouble(paper['gst_rate_kg'], _toDouble(cup['gst_rate_kg'], 10.0)), 2);
    final freightRate = roundTo(_toDouble(paper['freight_rate_kg'], _toDouble(cup['freight_rate_kg'], 2.0)), 2);
    final totalLandedRateKg = roundTo(paperRate + gstRate + freightRate, 2);
    final monthlyBlankInvestment = roundTo(blanksRequiredMonthKg * totalLandedRateKg, 2);

    final paperBlankCost = roundTo(paperRate * perPieceWeightKg, 3);
    final gstCost = roundTo(gstRate * perPieceWeightKg, 3);
    final freightCost = roundTo(freightRate * perPieceWeightKg, 3);
    final blankCost = roundTo(totalLandedRateKg * perPieceWeightKg, 3);
    final conversionCost = roundTo(_toDouble(cup['conversion_cost'], 0.120), 3);
    final baseCost = roundTo(blankCost + conversionCost, 3);

    var minMarginPaise = _toInt(cup['min_margin_paise'], 0);
    if (minMarginPaise <= 0) {
      minMarginPaise = max(1, (_toDouble(cup['min_selling_margin'], 0.010) * 100).round());
    }
    var maxMarginPaise = _toInt(cup['max_margin_paise'], 0);
    if (maxMarginPaise <= 0) maxMarginPaise = max(9, minMarginPaise);
    if (maxMarginPaise < minMarginPaise) maxMarginPaise = minMarginPaise;
    var marginStepPaise = _toInt(cup['margin_step_paise'], 1);
    if (marginStepPaise <= 0) marginStepPaise = 1;

    var minSellingMargin = roundTo(_toDouble(cup['min_selling_margin'], minMarginPaise * 0.010), 3);
    if (minSellingMargin < roundTo(minMarginPaise * 0.010, 3) - 0.0001) {
      minSellingMargin = roundTo(minMarginPaise * 0.010, 3);
    }
    final maxSellingMargin = roundTo(maxMarginPaise * 0.010, 3);
    final hiddenTiersStr = (cup['hidden_rate_tiers'] ?? '').toString();
    final hiddenTiersList = hiddenTiersStr.split(',').map((e) => e.trim()).where((e) => e.isNotEmpty).toList();

    final roundedBaseCost = roundUpHalfPaisa(baseCost);
    final allowedPresets = buildAllowedPricePresets(baseCost, minSellingMargin, maxSellingMargin);
    final minAllowedRate = roundTo(roundedBaseCost + minSellingMargin, 3);

    double sellingRate;
    if (customRate != null) {
      sellingRate = roundTo(customRate, 3);
    } else {
      final saved = cup['selected_selling_rate'];
      if (saved != null && _toDouble(saved, 0.0) >= (minAllowedRate - 0.0001)) {
        sellingRate = roundTo(_toDouble(saved, minAllowedRate), 3);
      } else {
        sellingRate = minAllowedRate;
      }
    }

    final profitPerPiece = roundTo(sellingRate - baseCost, 3);
    final monthlyProfit = roundTo(monthlyProduction * profitPerPiece, 2);

    final rateTiers = buildRateTiers(
      baseCost: baseCost,
      monthlyProduction: monthlyProduction,
      minP: minMarginPaise,
      maxP: maxMarginPaise,
      stepP: marginStepPaise,
      minSellingMargin: minSellingMargin,
      hiddenTiersList: hiddenTiersList,
    );

    final rmPct = sellingRate > 0 ? roundTo((blankCost / sellingRate) * 100.0, 1) : 0.0;
    final convPct = sellingRate > 0 ? roundTo((conversionCost / sellingRate) * 100.0, 1) : 0.0;
    final profPct = sellingRate > 0 ? roundTo((profitPerPiece / sellingRate) * 100.0, 1) : 0.0;

    final cartonCap = _toInt(carton['packing_qty'] ?? carton['capacity_pieces'], 4000);
    final cartonRate = roundTo(_toDouble(carton['rate'], 25.0), 3);
    final pkgCostPerPc = cartonCap > 0 ? roundTo(cartonRate / cartonCap, 3) : 0.0;

    return CupMetrics(
      id: cup['id'] as int?,
      name: (cup['name'] ?? '').toString(),
      paperName: (paper['name'] ?? '').toString(),
      gsm: _toDouble(cup['gsm'], _toDouble(paper['gsm'], 150.0)),
      blankPcs: blankPcs,
      blankWeightKg: blankWeightKg,
      perPieceWeightKg: perPieceWeightKg,
      perPieceWeightGm: perPieceWeightGm,
      finishedCupWeightGm: finishedCupWeightGm,
      bottomGrossWeightGm: bottomGrossWeightGm,
      bottomRateKg: bottomRateKg,
      productionPerDay: productionPerDay,
      workingDaysMonth: workingDays,
      monthlyProduction: monthlyProduction,
      blanksRequiredDayKg: blanksRequiredDayKg,
      blanksRequiredMonthKg: blanksRequiredMonthKg,
      monthlyBottomRequiredKg: monthlyBottomRequiredKg,
      monthlyBottomInvestment: monthlyBottomInvestment,
      paperRateKg: paperRate,
      gstRateKg: gstRate,
      freightRateKg: freightRate,
      totalLandedRateKg: totalLandedRateKg,
      monthlyBlankInvestment: monthlyBlankInvestment,
      paperBlankCost: paperBlankCost,
      gstCost: gstCost,
      freightCost: freightCost,
      blankCost: blankCost,
      conversionCost: conversionCost,
      baseCost: baseCost,
      roundedBaseCost: roundedBaseCost,
      allowedPricePresets: allowedPresets,
      sellingRate: sellingRate,
      profitPerPiece: profitPerPiece,
      monthlyProfit: monthlyProfit,
      minSellingMargin: minSellingMargin,
      maxSellingMargin: maxSellingMargin,
      minMarginPaise: minMarginPaise,
      maxMarginPaise: maxMarginPaise,
      marginStepPaise: marginStepPaise,
      minAllowedRate: minAllowedRate,
      hiddenRateTiers: hiddenTiersStr,
      rawMaterialPct: rmPct,
      conversionPct: convPct,
      profitPct: profPct,
      rateTiers: rateTiers,
      paperId: paper['id'] as int?,
      paper: paper,
      polybagId: polybag['id'] as int?,
      polybag: polybag,
      hasPolybag: hasPolybag,
      cartonId: carton['id'] as int?,
      carton: carton,
      cupCartons: cupCartons,
      hasCarton: hasCarton,
      packagingCostPerPiece: pkgCostPerPc,
      cartonCapacity: cartonCap,
    );
  }

  static CupMetrics metricsFromSavedCosting(
    Map<String, dynamic> sc, {
    List<Map<String, dynamic>> allCartons = const [],
  }) {
    final baseCost = _toDouble(sc['base_cost'], 0.0);
    final minSm = _toDouble(sc['min_selling_margin'], 0.010);
    final maxSm = _toDouble(sc['max_selling_margin'], 0.090);
    final minP = max(1, _toInt(sc['min_margin_paise'], 1));
    final maxP = max(minP, _toInt(sc['max_margin_paise'], 9));
    final stepP = max(1, _toInt(sc['margin_step_paise'], 1));
    final hiddenStr = (sc['hidden_rate_tiers'] ?? '').toString();
    final hiddenList = hiddenStr.split(',').map((e) => e.trim()).where((e) => e.isNotEmpty).toList();
    final monthlyProd = _toInt(sc['monthly_production'], 0);
    final btmWt = _toDouble(sc['bottom_gross_weight_gm'], 0.0);
    final btmRate = _toDouble(sc['bottom_rate_kg'], 0.0);
    final mBtmKg = roundTo((monthlyProd * btmWt) / 1000.0, 2);
    final mBtmInv = roundTo(mBtmKg * btmRate, 2);

    final blankPcs = max(1, _toInt(sc['blank_pcs'], 50));
    final blankWtKg = _toDouble(sc['blank_weight_kg'], 0.077);
    final perPcWtKg = blankWtKg / blankPcs;
    final perPcWtGm = _toDouble(sc['per_piece_weight_gm'], roundTo(perPcWtKg * 1000.0, 3));
    final pRateKg = _toDouble(sc['paper_rate_kg'], 104.0);
    final gRateKg = _toDouble(sc['gst_rate_kg'], 10.0);
    final fRateKg = _toDouble(sc['freight_rate_kg'], 2.0);
    final landed = _toDouble(sc['total_landed_rate_kg'], roundTo(pRateKg + gRateKg + fRateKg, 2));
    final prodDay = _toInt(sc['production_per_day'], 90000);
    final wDays = _toInt(sc['working_days_month'], 25);
    final dailyKg = roundTo((prodDay * perPcWtGm) / 1000.0, 2);
    final monthKg = roundTo(dailyKg * wDays, 2);

    final roundedBase = roundUpHalfPaisa(baseCost);
    final presets = buildAllowedPricePresets(baseCost, minSm, maxSm);
    final tiers = buildRateTiers(
      baseCost: baseCost,
      monthlyProduction: monthlyProd,
      minP: minP,
      maxP: maxP,
      stepP: stepP,
      minSellingMargin: minSm,
      hiddenTiersList: hiddenList,
    );

    final cupId = sc['cup_id'] as int?;
    final matchingCartons = cupId != null
        ? allCartons.where((c) => c['cup_id'] == cupId).toList()
        : <Map<String, dynamic>>[];

    return CupMetrics(
      id: cupId,
      name: (sc['cup_name'] ?? 'Saved Costing').toString(),
      paperName: (sc['paper_name'] ?? '').toString(),
      gsm: _toDouble(sc['gsm'], 150.0),
      blankPcs: blankPcs,
      blankWeightKg: blankWtKg,
      perPieceWeightKg: perPcWtKg,
      perPieceWeightGm: perPcWtGm,
      finishedCupWeightGm: _toDouble(sc['finished_cup_weight_gm'], 1.850),
      bottomGrossWeightGm: btmWt,
      bottomRateKg: btmRate,
      productionPerDay: prodDay,
      workingDaysMonth: wDays,
      monthlyProduction: monthlyProd,
      blanksRequiredDayKg: dailyKg,
      blanksRequiredMonthKg: monthKg,
      monthlyBottomRequiredKg: mBtmKg,
      monthlyBottomInvestment: mBtmInv,
      paperRateKg: pRateKg,
      gstRateKg: gRateKg,
      freightRateKg: fRateKg,
      totalLandedRateKg: landed,
      monthlyBlankInvestment: roundTo(monthKg * landed, 2),
      paperBlankCost: roundTo(pRateKg * perPcWtKg, 3),
      gstCost: roundTo(gRateKg * perPcWtKg, 3),
      freightCost: roundTo(fRateKg * perPcWtKg, 3),
      blankCost: _toDouble(sc['blank_cost'], 0.0),
      conversionCost: _toDouble(sc['conversion_cost'], 0.120),
      baseCost: baseCost,
      roundedBaseCost: roundedBase,
      allowedPricePresets: presets,
      sellingRate: _toDouble(sc['selling_rate'], roundedBase + minSm),
      profitPerPiece: _toDouble(sc['profit_per_piece'], 0.0),
      monthlyProfit: _toDouble(sc['monthly_profit'], 0.0),
      minSellingMargin: minSm,
      maxSellingMargin: maxSm,
      minMarginPaise: minP,
      maxMarginPaise: maxP,
      marginStepPaise: stepP,
      minAllowedRate: roundTo(roundedBase + minSm, 3),
      hiddenRateTiers: hiddenStr,
      rawMaterialPct: _toDouble(sc['raw_material_pct'], 0.0),
      conversionPct: _toDouble(sc['conversion_pct'], 0.0),
      profitPct: _toDouble(sc['profit_pct'], 0.0),
      rateTiers: tiers,
      paperId: null,
      paper: {'name': sc['paper_name'] ?? '', 'gsm': sc['gsm'] ?? 150.0},
      polybagId: null,
      polybag: {'name': sc['polybag_name'] ?? 'Not Attached'},
      hasPolybag: false,
      cartonId: null,
      carton: {'name': sc['carton_name'] ?? 'Not Attached'},
      cupCartons: matchingCartons,
      hasCarton: false,
      packagingCostPerPiece: 0.0,
      cartonCapacity: 4000,
      notes: (sc['notes'] ?? '').toString(),
      savedDate: (sc['saved_date'] ?? '').toString(),
      savedCostingId: sc['id'] as int?,
    );
  }

  /// Natural ascending sort helper matching Python _natural_sort_key
  static int compareNatural(String a, String b) {
    final ka = _naturalTokens(a);
    final kb = _naturalTokens(b);
    final len = min(ka.length, kb.length);
    for (var i = 0; i < len; i++) {
      final pa = ka[i];
      final pb = kb[i];
      if (pa is double && pb is double) {
        final cmp = pa.compareTo(pb);
        if (cmp != 0) return cmp;
      } else if (pa is double && pb is String) {
        return -1;
      } else if (pa is String && pb is double) {
        return 1;
      } else {
        final cmp = pa.toString().compareTo(pb.toString());
        if (cmp != 0) return cmp;
      }
    }
    return ka.length.compareTo(kb.length);
  }

  static List<Object> _naturalTokens(String text) {
    final s = text.trim().toLowerCase();
    final reg = RegExp(r'\d+(?:\.\d+)?|[^\d]+');
    final out = <Object>[];
    for (final m in reg.allMatches(s)) {
      final tok = m.group(0) ?? '';
      if (tok.isEmpty) continue;
      final numVal = double.tryParse(tok);
      if (numVal != null && RegExp(r'^\d+(?:\.\d+)?$').hasMatch(tok)) {
        out.add(numVal);
      } else {
        out.add(tok);
      }
    }
    return out;
  }

  static List<Map<String, dynamic>> sortPapers(List<Map<String, dynamic>> rows) {
    final list = List<Map<String, dynamic>>.from(rows);
    list.sort((a, b) {
      final c1 = _toDouble(a['gsm'], 0).compareTo(_toDouble(b['gsm'], 0));
      if (c1 != 0) return c1;
      final c2 = compareNatural((a['name'] ?? '').toString(), (b['name'] ?? '').toString());
      if (c2 != 0) return c2;
      return _toInt(a['id'], 0).compareTo(_toInt(b['id'], 0));
    });
    return list;
  }

  static List<Map<String, dynamic>> sortCups(List<Map<String, dynamic>> rows) {
    final list = List<Map<String, dynamic>>.from(rows);
    list.sort((a, b) {
      final gsmA = _toDouble(a['gsm'], 0);
      final gsmB = _toDouble(b['gsm'], 0);
      final cGsm = gsmA.compareTo(gsmB);
      if (cGsm != 0) return cGsm;
      final cName = compareNatural((a['name'] ?? '').toString(), (b['name'] ?? '').toString());
      if (cName != 0) return cName;
      final pNameA = (a['paper_name'] ?? '').toString();
      final pNameB = (b['paper_name'] ?? '').toString();
      final cPaper = compareNatural(pNameA, pNameB);
      if (cPaper != 0) return cPaper;
      return _toInt(a['id'], 0).compareTo(_toInt(b['id'], 0));
    });
    return list;
  }

  static double _toDouble(dynamic v, double def) {
    if (v == null) return def;
    if (v is num) return v.toDouble();
    return double.tryParse(v.toString()) ?? def;
  }

  static int _toInt(dynamic v, int def) {
    if (v == null) return def;
    if (v is int) return v;
    if (v is num) return v.toInt();
    return int.tryParse(v.toString()) ?? double.tryParse(v.toString())?.round() ?? def;
  }
}
