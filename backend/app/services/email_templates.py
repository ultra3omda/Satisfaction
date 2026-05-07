"""Email body builders — reproduisent les vrais modèles MEDIANET.

Trois variantes basées sur les exemples fournis :
  - TPL_PROJ_FR : projet one-shot français (ex. CILSS ecoagris)
  - TPL_PROJ_EN : projet one-shot anglais (ex. AWF website)
  - Contrat (TPL_HOST / TPL_DIGI / TPL_RUN) : invitation périodique sobre

Chaque builder retourne (subject, html_body, text_body).

Variables de personnalisation :
  - civility   : 'M.' | 'Mme' (None → déduit du genre via prénom — TODO)
  - last_name  : 'KHATTECHE' (préféré : majuscules pour formel)
  - first_name : 'Jaafar' (utilisé si pas de last_name)
  - project_label : 'AWF website' | 'plateformes CILSS ecoagris.cilss.int' …
                    → tiré de contract.raw_label (Odoo) ou modifiable depuis l'UI
  - project_url   : 'https://www.africanwaterfacility.org/' (optionnel)
  - survey_url    : URL pré-remplie du Google Form (avec le token)
  - pixel_url     : pixel de tracking (https://api/track/<token>.png)
  - unsubscribe_url : lien désinscription RGPD
  - sender_name   : 'MEDIANET' (par défaut)
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class EmailBuildContext:
    civility: str | None
    last_name: str | None
    first_name: str | None
    project_label: str | None
    project_url: str | None
    survey_url: str
    pixel_url: str
    unsubscribe_url: str
    sender_name: str = "MEDIANET"


def _greeting(ctx: EmailBuildContext, lang: str) -> str:
    """Renvoie 'Bonjour M. KHATTECHE,' ou 'Hello Mr. KARGBO,'."""
    if ctx.last_name:
        if lang == "en":
            title = "Mr." if (ctx.civility or "").lower() in ("m.", "mr", "mr.", "monsieur") else (
                "Ms." if ctx.civility else "Mr."
            )
            return f"Hello {title} {ctx.last_name},"
        title = ctx.civility or "M."
        return f"Bonjour {title} {ctx.last_name},"
    if ctx.first_name:
        if lang == "en":
            return f"Hello {ctx.first_name},"
        return f"Bonjour {ctx.first_name},"
    return "Hello," if lang == "en" else "Bonjour,"


# ──────────────────────────────────────────────────────────────────────
# Layout commun
# ──────────────────────────────────────────────────────────────────────


def _wrap_html(inner_html: str, ctx: EmailBuildContext) -> str:
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8" /></head>
<body style="margin:0;padding:0;background:#f4f6f9;font-family:Arial,Helvetica,sans-serif;color:#222">
  <table width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr><td align="center">
      <table width="600" cellpadding="0" cellspacing="0" border="0"
             style="background:#fff;margin:24px 0;border-radius:8px;overflow:hidden">
        <tr><td style="padding:24px 32px;background:#1F4E79;color:#fff">
          <strong style="font-size:18px">{ctx.sender_name}</strong>
        </td></tr>
        <tr><td style="padding:24px 32px;line-height:1.6;font-size:14px">
{inner_html}
          <p style="font-size:11px;color:#999;margin-top:32px;border-top:1px solid #eee;padding-top:12px">
            Vous recevez cet e-mail car votre adresse est référencée dans notre base client.
            <a href="{ctx.unsubscribe_url}" style="color:#999">Se désabonner</a>.
          </p>
        </td></tr>
      </table>
    </td></tr>
  </table>
  <img src="{ctx.pixel_url}" width="1" height="1" alt=""
       style="display:block;border:0;width:1px;height:1px" />
</body></html>"""


# ──────────────────────────────────────────────────────────────────────
# 1) Projet one-shot — FR  (ex. CILSS ecoagris)
# ──────────────────────────────────────────────────────────────────────


def build_proj_fr_email(ctx: EmailBuildContext) -> tuple[str, str, str]:
    project = ctx.project_label or "votre projet"
    project_html = project
    if ctx.project_url:
        project_html = f"{project} (<a href=\"{ctx.project_url}\">{ctx.project_url}</a>)"

    subject = f"[MEDIANET] Enquête de satisfaction — {project}"
    inner = f"""
          <p>{_greeting(ctx, "fr")}</p>
          <p>Dans le cadre de l'amélioration des prestations de MEDIANET, je me permets de vous
             envoyer notre enquête de satisfaction concernant la conception et le développement
             de {project_html}.</p>
          <p>Merci de bien vouloir y répondre dès que vous avez un petit moment.</p>
          <p style="margin:24px 0">Voici le lien :
            <a href="{ctx.survey_url}"
               style="background:#1F4E79;color:#fff;padding:10px 20px;
                      text-decoration:none;border-radius:6px;display:inline-block;margin-top:8px">
              Répondre à l'enquête
            </a>
          </p>
          <p>Merci d'avance pour votre collaboration et votre retour.</p>
          <p>Bien à vous,<br />L'équipe {ctx.sender_name}</p>
"""
    text = f"""{_greeting(ctx, "fr")}

Dans le cadre de l'amélioration des prestations de MEDIANET, je me permets de vous
envoyer notre enquête de satisfaction concernant la conception et le développement de {project}.

Merci de bien vouloir y répondre dès que vous avez un petit moment.

Voici le lien : {ctx.survey_url}

Merci d'avance pour votre collaboration et votre retour.

Bien à vous,
L'équipe {ctx.sender_name}
"""
    return subject, _wrap_html(inner, ctx), text


# ──────────────────────────────────────────────────────────────────────
# 2) Projet one-shot — EN  (ex. AWF website)
# ──────────────────────────────────────────────────────────────────────


def build_proj_en_email(ctx: EmailBuildContext) -> tuple[str, str, str]:
    project = ctx.project_label or "your project"
    project_html = project
    if ctx.project_url:
        project_html = f"{project} (<a href=\"{ctx.project_url}\">{ctx.project_url}</a>)"

    subject = f"[MEDIANET] Satisfaction survey — {project}"
    inner = f"""
          <p>{_greeting(ctx, "en")}</p>
          <p>As part of our efforts to improve MEDIANET's services, I would like to send you our
             satisfaction survey concerning the design and development of {project_html}.</p>
          <p>We would greatly appreciate it if you could take a moment to complete the survey.</p>
          <p style="margin:24px 0">Here is the link:
            <a href="{ctx.survey_url}"
               style="background:#1F4E79;color:#fff;padding:10px 20px;
                      text-decoration:none;border-radius:6px;display:inline-block;margin-top:8px">
              Take the survey
            </a>
          </p>
          <p>Thank you in advance for your cooperation and feedback.</p>
          <p>Kind regards,<br />The {ctx.sender_name} team</p>
"""
    text = f"""{_greeting(ctx, "en")}

As part of our efforts to improve MEDIANET's services, I would like to send you our
satisfaction survey concerning the design and development of {project}.

We would greatly appreciate it if you could take a moment to complete the survey.
Here is the link: {ctx.survey_url}

Thank you in advance for your cooperation and feedback.

Kind regards,
The {ctx.sender_name} team
"""
    return subject, _wrap_html(inner, ctx), text


# ──────────────────────────────────────────────────────────────────────
# 3) Contrat (Hosting / Marketing / RUN)  (ex. KHATTECHE)
# ──────────────────────────────────────────────────────────────────────


def build_contract_email(ctx: EmailBuildContext, lang: str = "fr") -> tuple[str, str, str]:
    if lang == "en":
        subject = "[MEDIANET] Customer satisfaction survey"
        inner = f"""
          <p>{_greeting(ctx, "en")}</p>
          <p>As part of our continuous improvement approach and to ensure our customers'
             satisfaction, MEDIANET would like to gather your feedback through this survey.
             It will only take a few minutes.</p>
          <p>We would appreciate your response as soon as you have a short moment.</p>
          <p style="margin:24px 0">Here is the link:
            <a href="{ctx.survey_url}"
               style="background:#1F4E79;color:#fff;padding:10px 20px;
                      text-decoration:none;border-radius:6px;display:inline-block;margin-top:8px">
              Take the survey
            </a>
          </p>
          <p>Thank you in advance for your cooperation and feedback.</p>
          <p>Kind regards,<br />The {ctx.sender_name} team</p>
"""
        text = f"""{_greeting(ctx, "en")}

As part of our continuous improvement approach and to ensure our customers' satisfaction,
MEDIANET would like to gather your feedback through this survey. It will only take a few minutes.

Please respond as soon as you have a short moment.
Here is the link: {ctx.survey_url}

Thank you in advance.

Kind regards,
The {ctx.sender_name} team
"""
        return subject, _wrap_html(inner, ctx), text

    subject = "[MEDIANET] Enquête de satisfaction client"
    inner = f"""
          <p>{_greeting(ctx, "fr")}</p>
          <p>Dans le cadre de notre démarche d'amélioration continue et afin de garantir
             la satisfaction de nos clients, MEDIANET souhaite obtenir votre retour à
             travers cette enquête. Cela vous prendra quelques minutes !</p>
          <p>Merci de bien vouloir y répondre dès que vous avez un petit moment.</p>
          <p style="margin:24px 0">Voici le lien :
            <a href="{ctx.survey_url}"
               style="background:#1F4E79;color:#fff;padding:10px 20px;
                      text-decoration:none;border-radius:6px;display:inline-block;margin-top:8px">
              Répondre à l'enquête
            </a>
          </p>
          <p>Merci d'avance pour votre collaboration et votre retour.</p>
          <p>Bien à vous,<br />L'équipe {ctx.sender_name}</p>
"""
    text = f"""{_greeting(ctx, "fr")}

Dans le cadre de notre démarche d'amélioration continue et afin de garantir la satisfaction
de nos clients, MEDIANET souhaite obtenir votre retour à travers cette enquête. Cela vous
prendra quelques minutes !

Merci de bien vouloir y répondre dès que vous avez un petit moment.
Voici le lien : {ctx.survey_url}

Merci d'avance pour votre collaboration et votre retour.

Bien à vous,
L'équipe {ctx.sender_name}
"""
    return subject, _wrap_html(inner, ctx), text


# ──────────────────────────────────────────────────────────────────────
# Registry — picks the right builder from template_code
# ──────────────────────────────────────────────────────────────────────


def build_email_for_template(
    template_code: str,
    template_language: str,
    ctx: EmailBuildContext,
) -> tuple[str, str, str]:
    """Returns (subject, html, text) — never raises, falls back to contract style."""
    code = (template_code or "").upper()
    lang = (template_language or "fr").lower()
    if code == "TPL_PROJ_EN":
        return build_proj_en_email(ctx)
    if code == "TPL_PROJ_FR":
        return build_proj_fr_email(ctx)
    # TPL_HOST / TPL_DIGI / TPL_RUN → contract style, in the template's language
    return build_contract_email(ctx, lang=lang)
