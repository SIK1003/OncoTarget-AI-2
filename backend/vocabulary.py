"""Gene aliases and drug names shared by extraction and recommendation. Edit them here only."""

from backend.cancer_genes import LONG_NAMES, SYMBOLS

TARGET_ALIASES = {

    "EGFR": [
        "EGFR",
        "ERBB1",
        "epidermal growth factor receptor",
    ],
    "HER2": [
        "HER2",
        "ERBB2",
        "human epidermal growth factor receptor 2",
    ],
    "MET": [
        "MET",
        "c-MET",
        "hepatocyte growth factor receptor",
    ],
    "KRAS": [
        "KRAS",
        "K-Ras",
    ],
    "NRAS": [
        "NRAS",
        "N-Ras",
    ],
    "BRAF": [
        "BRAF",
        "B-Raf",
    ],
    "ALK": [
        "ALK",
        "anaplastic lymphoma kinase",
    ],
    "ROS1": [
        "ROS1",
        "ROS-1",
    ],
    "RET": [
        "RET",
        "RET proto-oncogene",
    ],
    "NTRK": [
        "NTRK",
        "TRK",
        "NTRK1",
        "NTRK2",
        "NTRK3",
    ],
    "PIK3CA": ["PIK3CA"],
    "PTEN": ["PTEN"],
    "TP53": [
        "TP53",
        "p53",
    ],
    "STK11": ["STK11"],
    "IKZF1": ["IKZF1"],
    "KEAP1": ["KEAP1"],
    "APC": ["APC"],
    "SMAD4": ["SMAD4"],
    "CTNNB1": ["CTNNB1"],
    "BRCA1": ["BRCA1"],
    "BRCA2": ["BRCA2"],
    "PDGFRA": ["PDGFRA"],
    "KIT": [
        "KIT",
        "c-KIT",
    ],
    "FGFR1": ["FGFR1"],
    "FGFR2": ["FGFR2"],
    "FGFR3": ["FGFR3"],
    "IDH1": ["IDH1"],
    "IDH2": ["IDH2"],
    "TERT": ["TERT"],
    "RB1": ["RB1"],
    "MYC": ["MYC"],
    "AKT1": ["AKT1"],
    "MTOR": [
        "MTOR",
        "mTOR",
    ],
    "ATM": ["ATM"],
}

for _symbol in SYMBOLS:
    TARGET_ALIASES.setdefault(_symbol, [_symbol] + LONG_NAMES.get(_symbol, []))


DRUGS = [

    # EGFR / ERBB

    "osimertinib",
    "gefitinib",
    "erlotinib",
    "afatinib",
    "dacomitinib",
    "mobocertinib",
    "amivantamab",
    "lazertinib",
    "cetuximab",
    "panitumumab",

    # HER2

    "trastuzumab",
    "pertuzumab",
    "trastuzumab deruxtecan",
    "ado-trastuzumab emtansine",
    "tucatinib",
    "neratinib",
    "lapatinib",

    # KRAS / BRAF / MEK

    "sotorasib",
    "adagrasib",
    "divarasib",
    "encorafenib",
    "vemurafenib",
    "dabrafenib",
    "trametinib",
    "binimetinib",
    "selumetinib",

    # ALK / ROS1 / NTRK / RET

    "alectinib",
    "brigatinib",
    "lorlatinib",
    "crizotinib",
    "entrectinib",
    "repotrectinib",
    "larotrectinib",
    "selpercatinib",
    "pralsetinib",

    # MET

    "savolitinib",
    "capmatinib",
    "tepotinib",

    # FGFR / KIT / PDGFRA

    "erdafitinib",
    "pemigatinib",
    "futibatinib",
    "imatinib",
    "avapritinib",
    "ripretinib",

    # PI3K / AKT / MTOR

    "alpelisib",
    "capivasertib",
    "ipatasertib",
    "everolimus",
    "temsirolimus",

    # BRCA / DNA damage response

    "olaparib",
    "niraparib",
    "rucaparib",
    "talazoparib",
    "adavosertib",

    # IDH

    "ivosidenib",
    "enasidenib",
    "vorasidenib",

    # Immunotherapy

    "pembrolizumab",
    "nivolumab",
    "atezolizumab",
    "durvalumab",
    "avelumab",
    "ipilimumab",
    "cemiplimab",

    # Chemotherapy

    "docetaxel",
    "paclitaxel",
    "cisplatin",
    "carboplatin",
    "pemetrexed",
    "gemcitabine",
    "doxorubicin",
    "etoposide",
    "fluorouracil",
    "5-fluorouracil",
    "capecitabine",

    # Added targeted and endocrine agents

    "palbociclib", "ribociclib", "abemaciclib", "gilteritinib", "midostaurin", "quizartinib",
    "ruxolitinib", "fedratinib", "venetoclax", "ibrutinib", "acalabrutinib", "zanubrutinib",
    "pirtobrutinib", "enzalutamide", "apalutamide", "darolutamide", "elacestrant", "fulvestrant",
    "tamoxifen", "letrozole", "anastrozole", "tazemetostat", "asciminib", "dasatinib", "nilotinib",
    "bosutinib", "ponatinib", "cabozantinib", "vandetanib", "lenvatinib", "sorafenib", "sunitinib",
    "regorafenib", "pazopanib", "axitinib", "bevacizumab", "ramucirumab", "cobimetinib",
    "tovorafenib", "infigratinib", "idelalisib", "belzutifan", "olutasidenib", "revumenib",
    "inavolisib", "ensartinib", "taletrectinib", "bortezomib", "vorinostat",

]
