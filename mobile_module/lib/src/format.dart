/// `JJ/MM/AAAA`.
String formaterDate(DateTime d) =>
    '${d.day.toString().padLeft(2, '0')}/${d.month.toString().padLeft(2, '0')}/${d.year}';

/// « 1 jour », « 3 jours ».
String pluriel(int n, String singulier, [String? pluriel]) => '$n ${n > 1 ? (pluriel ?? '${singulier}s') : singulier}';
