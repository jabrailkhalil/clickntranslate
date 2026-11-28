package dev.clickn.translate.translate

import dev.clickn.translate.data.NiuTransMode
import java.util.Collections
import java.util.Locale

internal object NiuTransLanguageCatalog {
    private class Catalog(codes: String) {
        private val canonical = codes.splitToSequence(' ', '\n').filter(String::isNotBlank).associateBy { it.lowercase(Locale.ROOT) }
        val codes: Set<String> = Collections.unmodifiableSet(canonical.values.toSet())

        fun lookup(value: String): String? = canonical[value]
    }

    private val flash = Catalog(
        """
aa ab ace ach acr acu ada adh af agr ake alz am amk amu an ang any ar arn arq ast ata aym az azb ba
bam bas bba bbc bch bci bcl bdh bdu be bem ber bfa bg bhw bi bin bn bno bnp bqj bqp br bs bsn bts
btx bum bus byr bzj ca cab cak cas cbl cce ccp cdf ceb cfm cha che chk chq chr cht chw cjk cjp ckb
cki cnh cni co cop cpb crh crp crs cs csb ctd cv cy czt da de dhv dik dje djk dop dsb dtp dua duo dv
dyu dz ee efi el en enx eo es et eu fa fi fil fj fo fon fr fr-CA frm frp fur fuv fy ga gaa gbi gbo
gd gil gl gn gnw gof gu gub guc gug gur guw gv gym ha haw he her hi hil hlb hmo hne hr hsb ht hu hui
hup huv hwc hy ia iba ibg id ie ifa ifb ify ig ikk ilo io iou is ish iso it izz ja jac jae jbo jiv
jmc jv jy ka kab kac kam kbh kbo kbp kea kek keo kg kik kk kl kle km kmb kn knj ko kpg kqn kr krs
ksd ksw ku kua kw kwy ky kyu la lb lcm lcp lfn lg li ln lnd lo loz lsi lt lua lub lue lun lus lv mad
mah mai mam map mau mbb mdy me meu mfe mg mgr mhr mi mk ml mn mni mo mos mps mr mrj mrw ms mt muv
mwl mww mxv my nav nb nba nch ncj ncx ndc ndo nds ne ngl nhg nia nij niu nl nn no nop nr nso ntm ny
nyk nyn nyu nyy nzi oc ojb om ond or os otq pa pag pam pap pck pcm pdt pil pis pl plt poh pon pot
ppk prk ps pss pt pt-BR ptu quc qug quh quw quy quz qvi qxr rar rmn rn rnd ro ru rug rw sa sc sco sd
se seh sg sh shi shn shp si sid sk sl sm sn so sop spy sq sr srm ss ssd ssx st su sv sw swc swp sxn
syc ta tbz tdt te teo tet tex tg tgl th tig tih tiv tk tlh tll tmh tn to toj toki top tpi tpm tr ts
tsc tt ttj tum tvl tw ty tyv tzh tzo udm uk umb ur urh usp uz ve vi vmw vun wa wal war wes wls wlx
wol wrs wsk xal xh xsm yap yi yo yon yua yue zai zh zne zu zyb
""",
    )
    private val pro = Catalog(
        """
ar bn cht cs de en es fa fil fr gu he hi id it ja kk km ko mo mr ms my nl pl pt ru ta te th ti tr uk
ur vi yue zh
""",
    )

    val flashCodes: Set<String> get() = flash.codes
    val proCodes: Set<String> get() = pro.codes

    fun mapSource(code: String, mode: NiuTransMode): String? =
        if (code.trim().equals("auto", ignoreCase = true)) "auto" else mapTarget(code, mode)

    fun mapTarget(code: String, mode: NiuTransMode): String? {
        val tag = code.trim().replace('_', '-').lowercase(Locale.ROOT)
        val catalog = if (mode == NiuTransMode.FLASH) flash else pro
        catalog.lookup(tag)?.let { return it }
        val parts = tag.split('-')
        val language = parts.first()
        val wire = when (language) {
            "zh" -> when {
                "hant" in parts || "cht" in parts -> "cht"
                "hans" in parts || "chs" in parts -> "zh"
                parts.any { it == "tw" || it == "hk" || it == "mo" } -> "cht"
                else -> "zh"
            }
            "jp" -> "ja"
            "kor" -> "ko"
            "tl" -> "fil"
            "bo" -> if (mode == NiuTransMode.PRO) "ti" else language
            "mn" -> if (mode == NiuTransMode.PRO) "mo" else language
            else -> language
        }
        return catalog.lookup(wire)
    }
}
