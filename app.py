import json
import os
import uuid
import datetime
from pathlib import Path

import streamlit as st

from generator import (
    LENGTH_GUIDES, ANGLE_PROMPTS, VARIANT_ANGLES,
    generate_post, generate_variants, generate_ideas,
    generate_hooks, format_for_linkedin,
)
from checker import check_post
import history as hist

ACCOUNTS_FILE = Path(__file__).parent / "accounts.json"


def load_accounts():
    with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def get_api_key():
    return os.getenv("ANTHROPIC_API_KEY") or st.session_state.get("api_key_input")


def make_entry(account, subject, angle_key, length_key, post_text):
    return {
        "id": str(uuid.uuid4()),
        "date": datetime.datetime.now().isoformat(),
        "account_id": account.get("id", ""),
        "account_name": account.get("name", ""),
        "subject": subject,
        "angle": angle_key or "—",
        "length": length_key,
        "post": post_text,
        "published": False,
    }


# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="LinkedIn Post Machine",
    page_icon="💼",
    layout="wide",
)

st.title("LinkedIn Post Machine")
st.caption("Génère des posts LinkedIn qualitatifs, par compte, sans sonner IA.")

# ── Load accounts ─────────────────────────────────────────────────────────────
try:
    accounts = load_accounts()
except FileNotFoundError:
    st.error("Fichier accounts.json introuvable. Placez-le dans le même dossier que app.py.")
    st.stop()

account_names = [a["name"] for a in accounts]

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Compte LinkedIn")
    selected_name = st.selectbox("Choisir un compte", account_names)
    account = next(a for a in accounts if a["name"] == selected_name)

    st.divider()

    type_label = "🏢 Entreprise" if account["type"] == "entreprise" else "👤 Employé"
    st.markdown(f"**Type** : {type_label}")
    st.markdown(f"**Secteur** : {account['sector']}")
    st.markdown(f"**Objectif** : {account['goal']}")
    st.markdown(f"**Ton** : {account['tone']}")

    st.divider()

    st.markdown("**Clé API Anthropic**")
    env_key = os.getenv("ANTHROPIC_API_KEY")
    if env_key:
        st.success("Clé chargée depuis l'environnement.")
    else:
        api_key_input = st.text_input(
            "Entrer la clé API",
            type="password",
            placeholder="sk-ant-...",
            key="api_key_input",
        )

    st.divider()
    st.markdown(
        "Modifier les profils dans **accounts.json** puis relancer l'app.",
        help="Chaque compte a : nom, type, secteur, objectif, ton, bio, examples.",
    )

# ── Session state init ────────────────────────────────────────────────────────
if "generated_post" not in st.session_state:
    st.session_state.generated_post = ""
if "original_post" not in st.session_state:
    st.session_state.original_post = ""
if "last_params" not in st.session_state:
    st.session_state.last_params = {}
if "quality_warnings" not in st.session_state:
    st.session_state.quality_warnings = []
if "variants" not in st.session_state:
    st.session_state.variants = {}
if "ideas" not in st.session_state:
    st.session_state.ideas = []
if "pending_subject" not in st.session_state:
    st.session_state.pending_subject = ""
if "hooks" not in st.session_state:
    st.session_state.hooks = []
if "selected_hook" not in st.session_state:
    st.session_state.selected_hook = ""

# ── Tabs ──────────────────────────────────────────────────────────────────────
tab_generer, tab_idees, tab_historique = st.tabs(["Générer", "Idées", "Historique"])

# ════════════════════════════════════════════════════════════════════════════
# TAB : GÉNÉRER
# ════════════════════════════════════════════════════════════════════════════
with tab_generer:
    col1, col2 = st.columns([1, 1], gap="large")

    with col1:
        st.subheader("Paramètres du post")

        default_subject = st.session_state.pending_subject
        if st.session_state.pending_subject:
            st.session_state.pending_subject = ""

        subject = st.text_area(
            "Sujet ou idée du post",
            value=default_subject,
            placeholder="Ex : On vient d'automatiser la gestion des réservations d'une villa avec une IA. Voici ce qu'on a appris.",
            height=100,
        )

        context = st.text_area(
            "Contexte (optionnel)",
            placeholder="Ex : Hier, un client nous a appelés en panique — son système de réservation était tombé 3 heures avant l'arrivée de 12 yachts.",
            height=80,
        )

        length_key = st.radio(
            "Longueur",
            options=list(LENGTH_GUIDES.keys()),
            index=1,
            horizontal=True,
        )

        # Langue — défaut depuis le profil
        default_lang_index = 0 if account.get("language", "fr") == "fr" else 1
        lang_choice = st.radio(
            "Langue",
            options=["🇫🇷 Français", "🇬🇧 English"],
            index=default_lang_index,
            horizontal=True,
        )
        language_override = "fr" if lang_choice == "🇫🇷 Français" else "en"

        mode = st.radio(
            "Mode",
            options=["Direct", "Accroche d'abord", "3 versions"],
            horizontal=True,
        )

        if mode == "Direct":
            angle_key = st.selectbox(
                "Angle (optionnel)",
                options=list(ANGLE_PROMPTS.keys()),
            )
        elif mode == "3 versions":
            angle_key = None
            st.caption("Génère : Conseil pratique · Storytelling · Opinion (3 appels API)")
        else:
            angle_key = None

        if mode == "Accroche d'abord":
            hooks_btn = st.button("Générer les accroches", type="primary", use_container_width=True)
            generate_btn = False
        else:
            generate_btn = st.button("Générer le post", type="primary", use_container_width=True)
            hooks_btn = False

    with col2:
        st.subheader("Post généré")

        # ── Mode Accroche d'abord ─────────────────────────────────────────────
        if mode == "Accroche d'abord":
            if hooks_btn:
                if not subject.strip():
                    st.warning("Saisis un sujet avant de générer.")
                else:
                    api_key = get_api_key()
                    if not api_key:
                        st.error("Clé API manquante. Entre-la dans la sidebar.")
                    else:
                        with st.spinner("Génération des accroches..."):
                            try:
                                hooks = generate_hooks(
                                    account=account,
                                    subject=subject,
                                    length_key=length_key,
                                    api_key=api_key,
                                )
                                st.session_state.hooks = hooks
                                st.session_state.selected_hook = hooks[0] if hooks else ""
                                st.session_state.generated_post = ""
                                st.session_state.original_post = ""
                            except Exception as e:
                                st.error(f"Erreur : {e}")

            if st.session_state.hooks:
                selected = st.radio(
                    "Choisir une accroche :",
                    options=st.session_state.hooks,
                    key="hook_radio",
                )
                st.session_state.selected_hook = selected

                if st.button("Générer le post avec cette accroche", type="primary", use_container_width=True):
                    api_key = get_api_key()
                    if not api_key:
                        st.error("Clé API manquante. Entre-la dans la sidebar.")
                    else:
                        with st.spinner("Génération en cours..."):
                            try:
                                hook_subject = (
                                    f"{subject}\n"
                                    f"Le post doit commencer exactement par cette phrase : {st.session_state.selected_hook}"
                                )
                                post = generate_post(
                                    account=account,
                                    subject=hook_subject,
                                    length_key=length_key,
                                    angle_key="Aucun angle spécifique",
                                    api_key=api_key,
                                    language_override=language_override,
                                    context=context,
                                )
                                st.session_state.generated_post = post
                                st.session_state.original_post = ""
                                st.session_state.quality_warnings = check_post(post)
                                st.session_state.hooks = []
                                st.session_state.last_params = {
                                    "account": account,
                                    "subject": subject,
                                    "length_key": length_key,
                                    "angle_key": None,
                                    "language_override": language_override,
                                    "context": context,
                                }
                                hist.save_post(make_entry(account, subject, None, length_key, post))
                                st.rerun()
                            except Exception as e:
                                st.error(f"Erreur : {e}")

        # ── Mode Direct / 3 versions ──────────────────────────────────────────
        if generate_btn:
            if not subject.strip():
                st.warning("Saisis un sujet avant de générer.")
            else:
                api_key = get_api_key()
                if not api_key:
                    st.error("Clé API manquante. Entre-la dans la sidebar.")
                elif mode == "Direct":
                    with st.spinner("Génération en cours..."):
                        try:
                            post = generate_post(
                                account=account,
                                subject=subject,
                                length_key=length_key,
                                angle_key=angle_key,
                                api_key=api_key,
                                language_override=language_override,
                                context=context,
                            )
                            st.session_state.generated_post = post
                            st.session_state.original_post = ""
                            st.session_state.quality_warnings = check_post(post)
                            st.session_state.variants = {}
                            st.session_state.hooks = []
                            st.session_state.last_params = {
                                "account": account,
                                "subject": subject,
                                "length_key": length_key,
                                "angle_key": angle_key,
                                "language_override": language_override,
                                "context": context,
                            }
                            hist.save_post(make_entry(account, subject, angle_key, length_key, post))
                        except Exception as e:
                            st.error(f"Erreur : {e}")
                else:
                    with st.spinner("Génération de 3 versions en parallèle..."):
                        try:
                            variants = generate_variants(
                                account=account,
                                subject=subject,
                                length_key=length_key,
                                api_key=api_key,
                            )
                            st.session_state.variants = variants
                            st.session_state.generated_post = ""
                            st.session_state.original_post = ""
                            st.session_state.quality_warnings = []
                            st.session_state.hooks = []
                            st.session_state.last_params = {
                                "account": account,
                                "subject": subject,
                                "length_key": length_key,
                                "angle_key": None,
                                "language_override": language_override,
                                "context": context,
                            }
                        except Exception as e:
                            st.error(f"Erreur : {e}")

        # Affichage des 3 variantes
        if st.session_state.variants:
            variant_cols = st.columns(3)
            for col, angle in zip(variant_cols, VARIANT_ANGLES):
                with col:
                    result = st.session_state.variants.get(angle, "")
                    st.markdown(f"**{angle}**")
                    if result.startswith("__ERROR__:"):
                        st.error(result.replace("__ERROR__: ", ""))
                    else:
                        st.text_area(
                            label=angle,
                            value=result,
                            height=300,
                            label_visibility="collapsed",
                            key=f"variant_{angle}",
                        )
                        if st.button("Utiliser cette version", key=f"use_{angle}", use_container_width=True):
                            p = st.session_state.last_params
                            st.session_state.generated_post = result
                            st.session_state.original_post = ""
                            st.session_state.quality_warnings = check_post(result)
                            st.session_state.variants = {}
                            hist.save_post(make_entry(
                                p.get("account", account),
                                p.get("subject", ""),
                                angle,
                                p.get("length_key", length_key),
                                result,
                            ))
                            st.rerun()

        # Affichage du post sélectionné / Direct
        if st.session_state.generated_post:
            st.text_area(
                "Post (sélectionner tout pour copier)",
                value=st.session_state.generated_post,
                height=350,
                key="post_output",
            )

            btn_cols = st.columns(2)

            # Bouton Formater / Voir l'original
            with btn_cols[0]:
                if st.session_state.original_post:
                    if st.button("Voir l'original", use_container_width=True):
                        st.session_state.generated_post = st.session_state.original_post
                        st.session_state.original_post = ""
                        st.rerun()
                else:
                    if st.button("Formater pour LinkedIn", use_container_width=True):
                        api_key = get_api_key()
                        if api_key:
                            with st.spinner("Reformatage..."):
                                try:
                                    formatted = format_for_linkedin(
                                        st.session_state.generated_post, api_key
                                    )
                                    st.session_state.original_post = st.session_state.generated_post
                                    st.session_state.generated_post = formatted
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Erreur : {e}")

            # Bouton Régénérer (mode Direct uniquement)
            with btn_cols[1]:
                p = st.session_state.last_params
                if p and p.get("angle_key") is not None:
                    if st.button("Régénérer", use_container_width=True):
                        api_key = get_api_key()
                        if api_key:
                            with st.spinner("Régénération..."):
                                try:
                                    post = generate_post(
                                        account=p["account"],
                                        subject=p["subject"],
                                        length_key=p["length_key"],
                                        angle_key=p["angle_key"],
                                        api_key=api_key,
                                        language_override=p.get("language_override"),
                                        context=p.get("context"),
                                    )
                                    st.session_state.generated_post = post
                                    st.session_state.original_post = ""
                                    st.session_state.quality_warnings = check_post(post)
                                    hist.save_post(make_entry(
                                        p["account"], p["subject"], p["angle_key"], p["length_key"], post
                                    ))
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Erreur : {e}")

            word_count = len(st.session_state.generated_post.split())
            st.caption(f"~{word_count} mots")

            warnings = st.session_state.quality_warnings
            if not warnings:
                with st.expander("✓ Qualité OK", expanded=False):
                    st.success("Aucune violation des règles anti-IA détectée.")
            else:
                with st.expander(f"⚠ {len(warnings)} avertissement(s)", expanded=True):
                    for w in warnings:
                        icon = "⚠" if w.level == "error" else "ℹ"
                        line_info = f" (ligne {w.line})" if w.line else ""
                        st.markdown(f"{icon} {w.message}{line_info}")

        elif not st.session_state.variants and not st.session_state.hooks:
            st.info("Le post apparaîtra ici après génération.")


# ════════════════════════════════════════════════════════════════════════════
# TAB : IDÉES
# ════════════════════════════════════════════════════════════════════════════
with tab_idees:
    st.subheader(f"Idées de posts — {account['name']}")
    st.caption("Génère des suggestions de sujets adaptées au profil du compte sélectionné.")

    has_ideas = bool(st.session_state.ideas)
    btn_label = "Nouvelles idées" if has_ideas else "Suggérer des idées"

    if st.button(btn_label, type="primary"):
        api_key = get_api_key()
        if not api_key:
            st.error("Clé API manquante. Entre-la dans la sidebar.")
        else:
            with st.spinner("Génération des idées..."):
                try:
                    st.session_state.ideas = generate_ideas(account=account, api_key=api_key)
                    st.rerun()
                except Exception as e:
                    st.error(f"Erreur : {e}")

    if st.session_state.ideas:
        st.markdown("---")
        for i, idea in enumerate(st.session_state.ideas, start=1):
            col_text, col_btn = st.columns([5, 1])
            with col_text:
                st.markdown(f"**{i}.** {idea}")
            with col_btn:
                if st.button("→ Utiliser", key=f"idea_{i}", use_container_width=True):
                    st.session_state.pending_subject = idea
                    st.rerun()
    else:
        st.info('Clique sur "Suggérer des idées" pour générer des suggestions.')


# ════════════════════════════════════════════════════════════════════════════
# TAB : HISTORIQUE
# ════════════════════════════════════════════════════════════════════════════
with tab_historique:
    st.subheader("Historique des posts générés")

    all_posts = hist.load_posts()

    # Filtre par compte
    filter_options = ["Tous les comptes"] + sorted({p["account_name"] for p in all_posts})
    selected_filter = st.selectbox("Filtrer par compte", filter_options, key="hist_filter")

    if selected_filter == "Tous les comptes":
        filtered = all_posts
    else:
        filtered = [p for p in all_posts if p.get("account_name") == selected_filter]

    if not filtered:
        st.info("Aucun post généré pour l'instant.")
    else:
        st.caption(f"{len(filtered)} post(s)")
        for entry in filtered:
            date_str = entry.get("date", "")[:16].replace("T", " ")
            published = entry.get("published", False)
            post_id = entry.get("id", "")

            with st.expander(
                f"{'✓ ' if published else ''}{date_str} — {entry.get('account_name', '')} — {entry.get('subject', '')[:60]}",
                expanded=False,
            ):
                st.markdown(f"**Sujet :** {entry.get('subject', '')}")
                st.markdown(f"**Angle :** {entry.get('angle', '—')} · **Longueur :** {entry.get('length', '—')}")
                st.markdown("**Aperçu :**")
                preview = entry.get("post", "")[:200]
                st.text(preview + ("..." if len(entry.get("post", "")) > 200 else ""))

                c1, c2, c3 = st.columns(3)

                with c1:
                    pub_label = "Publié ✓" if published else "Marquer publié"
                    if st.button(pub_label, key=f"pub_{post_id}", use_container_width=True):
                        hist.mark_published(post_id)
                        st.rerun()

                with c2:
                    if st.button("→ Réutiliser le sujet", key=f"reuse_{post_id}", use_container_width=True):
                        st.session_state.pending_subject = entry.get("subject", "")
                        st.rerun()

                with c3:
                    if st.button("★ Ajouter aux exemples", key=f"ex_{post_id}", use_container_width=True):
                        added = hist.add_as_example(post_id, ACCOUNTS_FILE)
                        if added:
                            st.success("Ajouté aux exemples de style du compte.")
                        else:
                            st.info("Déjà présent dans les exemples.")
