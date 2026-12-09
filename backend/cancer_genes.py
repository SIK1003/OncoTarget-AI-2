"""
Additional cancer-related genes recognised in abstracts.

The symbols are matched in upper case only, so ordinary words are not read as
genes. The list was assembled by hand; check it against HGNC before relying on
it, and add the genes your users study.
"""

SYMBOLS = """
ABL1 AKT2 AKT3 ARAF ARID1A ARID1B ARID2 ASXL1 ATR AURKA AXL BAP1 BARD1 BCL2 BCL6 BCOR BCR BRIP1
BTK CALR CARD11 CBL CCND1 CCNE1 CD19 CD274 CDH1 CDK12 CDK2 CDK4 CDK6 CDKN1A CDKN1B CDKN2A CDKN2B
CEBPA CHEK1 CHEK2 CREBBP CRLF2 CSF1R CTLA4 CUL3 DDR2 DNMT3A EP300 EPHA2 ERBB3 ERBB4 ERCC2 ESR1
EZH2 FBXW7 FGF19 FGFR4 FLT3 FOXA1 FOXL2 GATA3 GNA11 GNAQ GNAS H3F3A HDAC1 HIF1A HNF1A HRAS JAK1
JAK2 JAK3 KDM5C KDM6A KDR KMT2A KMT2C KMT2D MAP2K1 MAP2K2 MAP3K1 MAPK1 MCL1 MDM2 MDM4 MED12 MEN1
MLH1 MPL MSH2 MSH6 MTAP MYCN MYD88 NF1 NF2 NFE2L2 NKX2-1 NOTCH1 NOTCH2 NPM1 NSD2 PALB2 PARP1 PBRM1
PDCD1 PDGFRB PIK3CB PIK3CD PIK3R1 PMS2 POLE PPP2R1A PRMT5 PTCH1 PTPN11 RAD51C RAD51D RAF1 RHOA
RICTOR RIT1 RNF43 RUNX1 SETD2 SF3B1 SMARCA2 SMARCA4 SMARCB1 SMO SOS1 SOX2 SPOP SRC SRSF2 STAG2
STAT3 SUZ12 SYK TACSTD2 TET2 TMPRSS2 TSC1 TSC2 U2AF1 VEGFA VHL WRN WT1 XPO1 YAP1 AR
""".split()

LONG_NAMES = {
    "AR": ["androgen receptor"],
    "BCL2": ["BCL-2"],
    "BTK": ["Bruton tyrosine kinase", "Bruton's tyrosine kinase"],
    "CD274": ["PD-L1", "programmed death-ligand 1"],
    "ESR1": ["estrogen receptor alpha", "oestrogen receptor alpha"],
    "FLT3": ["FMS-like tyrosine kinase 3"],
    "PDCD1": ["PD-1"],
    "CTLA4": ["CTLA-4"],
    "VEGFA": ["VEGF-A"],
}

# "AR" alone is also "adverse reaction" and more: require androgen or genetic context.
AR_CONTEXT = (
    r"androgen"
    r"|(?<![A-Za-z0-9])AR(?:-V\d+|[\s-]+(?:gene\s+)?(?:amplification|mutations?|splice|signal|inhibitors?"
    r"|antagonists?|degraders?|pathway|expression|variants?))"
)
