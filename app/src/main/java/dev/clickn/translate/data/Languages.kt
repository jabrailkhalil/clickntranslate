package dev.clickn.translate.data

import android.content.Context
import androidx.annotation.StringRes
import dev.clickn.translate.R
import java.util.Locale

data class Language(val code: String, @StringRes val nameRes: Int)

/** Resource-backed picker entries. Each enum name supplies its own language tag. */
private enum class LanguageLabel(@param:StringRes val resource: Int) {
    AUTO(R.string.lang_auto),
    SQ(R.string.lang_sq),
    AF(R.string.lang_af),
    AR(R.string.lang_ar),
    AN(R.string.lang_an),
    AS(R.string.lang_as),
    AZ(R.string.lang_az),
    AY(R.string.lang_ay),
    GA(R.string.lang_ga),
    ET(R.string.lang_et),
    OC(R.string.lang_oc),
    OM(R.string.lang_om),
    BA(R.string.lang_ba),
    EU(R.string.lang_eu),
    BE(R.string.lang_be),
    PAG(R.string.lang_pag),
    PAM(R.string.lang_pam),
    BG(R.string.lang_bg),
    IS(R.string.lang_is),
    PL(R.string.lang_pl),
    BS(R.string.lang_bs),
    FA(R.string.lang_fa),
    BHO(R.string.lang_bho),
    BR(R.string.lang_br),
    TN(R.string.lang_tn),
    TS(R.string.lang_ts),
    PRS(R.string.lang_prs),
    DA(R.string.lang_da),
    DE(R.string.lang_de),
    RU(R.string.lang_ru),
    FR(R.string.lang_fr),
    SA(R.string.lang_sa),
    FI(R.string.lang_fi),
    QU(R.string.lang_qu),
    KA(R.string.lang_ka),
    KN(R.string.lang_kn),
    GU(R.string.lang_gu),
    GN(R.string.lang_gn),
    KK(R.string.lang_kk),
    HT(R.string.lang_ht),
    KO(R.string.lang_ko),
    HA(R.string.lang_ha),
    NL(R.string.lang_nl),
    KY(R.string.lang_ky),
    GL(R.string.lang_gl),
    CA(R.string.lang_ca),
    CS(R.string.lang_cs),
    XH(R.string.lang_xh),
    HR(R.string.lang_hr),
    GOM(R.string.lang_gom),
    KMR(R.string.lang_kmr),
    CKB(R.string.lang_ckb),
    LA(R.string.lang_la),
    LV(R.string.lang_lv),
    LT(R.string.lang_lt),
    LN(R.string.lang_ln),
    LB(R.string.lang_lb),
    LMO(R.string.lang_lmo),
    RO(R.string.lang_ro),
    MG(R.string.lang_mg),
    MT(R.string.lang_mt),
    MR(R.string.lang_mr),
    ML(R.string.lang_ml),
    MS(R.string.lang_ms),
    MK(R.string.lang_mk),
    MAI(R.string.lang_mai),
    MI(R.string.lang_mi),
    MN(R.string.lang_mn),
    BN(R.string.lang_bn),
    MY(R.string.lang_my),
    NE(R.string.lang_ne),
    PA(R.string.lang_pa),
    PT(R.string.lang_pt),
    PS(R.string.lang_ps),
    JA(R.string.lang_ja),
    SV(R.string.lang_sv),
    SR(R.string.lang_sr),
    ST(R.string.lang_st),
    EO(R.string.lang_eo),
    NB(R.string.lang_nb),
    SK(R.string.lang_sk),
    SL(R.string.lang_sl),
    SW(R.string.lang_sw),
    CEB(R.string.lang_ceb),
    TG(R.string.lang_tg),
    TL(R.string.lang_tl),
    TT(R.string.lang_tt),
    TE(R.string.lang_te),
    TA(R.string.lang_ta),
    TH(R.string.lang_th),
    TR(R.string.lang_tr),
    TK(R.string.lang_tk),
    CY(R.string.lang_cy),
    WO(R.string.lang_wo),
    UR(R.string.lang_ur),
    UK(R.string.lang_uk),
    VI(R.string.lang_vi),
    UZ(R.string.lang_uz),
    ES(R.string.lang_es),
    SCN(R.string.lang_scn),
    HE(R.string.lang_he),
    EL(R.string.lang_el),
    HU(R.string.lang_hu),
    SU(R.string.lang_su),
    HY(R.string.lang_hy),
    ACE(R.string.lang_ace),
    IG(R.string.lang_ig),
    IT(R.string.lang_it),
    YI(R.string.lang_yi),
    HI(R.string.lang_hi),
    ID(R.string.lang_id),
    EN(R.string.lang_en),
    YUE(R.string.lang_yue),
    ZH_CN(R.string.lang_zh_cn),
    ZH_TW(R.string.lang_zh_tw),
    ZU(R.string.lang_zu);

    val language: Language = Language(
        code = when (name) {
            "ZH_CN" -> "zh-CN"
            "ZH_TW" -> "zh-TW"
            else -> name.lowercase(Locale.ROOT)
        },
        nameRes = resource,
    )
}

object Languages {
    val AUTO = LanguageLabel.AUTO.language
    val ZH_CN = LanguageLabel.ZH_CN.language
    val ZH_TW = LanguageLabel.ZH_TW.language

    val ALL: List<Language> = LanguageLabel.entries.map(LanguageLabel::language)
    private val byTag = LanguageLabel.entries.associateBy(LanguageLabel::name)
    private fun find(tag: String): Language? =
        byTag[tag.trim().replace('-', '_').uppercase(Locale.ROOT)]?.language

    fun byCode(code: String): Language = find(code) ?: AUTO

    fun nameOf(context: Context, code: String): String = find(code)?.let { context.getString(it.nameRes) }
        ?: languageDisplayName(code, context.resources.configuration.locales[0])

    fun search(context: Context, query: String): List<Language> =
        matchingLanguages(LanguageMenu.choices(context), query).map(LanguageChoice::language)
}
