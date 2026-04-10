import os
from concurrent.futures import ThreadPoolExecutor, as_completed
import anthropic
from dotenv import load_dotenv

load_dotenv()

LENGTH_GUIDES = {
    "Court (~150 mots)": "environ 150 mots, percutant et direct",
    "Moyen (~250 mots)": "environ 250 mots, développé mais sans rembourrage",
    "Long (~400 mots)": "environ 400 mots, avec contexte, développement et conclusion",
}

VARIANT_ANGLES = [
    "Conseil pratique",
    "Storytelling",
    "Opinion / prise de position",
]

ANGLE_PROMPTS = {
    "Aucun angle spécifique": "",
    "Conseil pratique": "Angle : conseil pratique, actionnable, que le lecteur peut appliquer tout de suite.",
    "Retour d'expérience": "Angle : retour d'expérience personnel ou observé, concret et honnête.",
    "Opinion / prise de position": "Angle : opinion tranchée, point de vue assumé, sans chercher à plaire à tout le monde.",
    "Question / débat": "Angle : poser une vraie question qui invite la réflexion ou le débat dans les commentaires.",
    "Storytelling": "Angle : commencer par une anecdote ou un moment précis, puis en tirer une leçon.",
}


def build_system_prompt(account: dict, language_override=None) -> str:
    account_type = account.get("type", "professionnel")
    name = account.get("name", "")
    sector = account.get("sector", "")
    goal = account.get("goal", "")
    tone = account.get("tone", "")
    bio = account.get("bio", "")
    language = language_override or account.get("language", "fr")

    lang_instruction = (
        "Réponds en français." if language == "fr" else "Réponds en anglais."
    )

    examples_section = ""
    examples = account.get("examples", [])
    if examples:
        formatted = "\n\n---\n\n".join(examples)
        examples_section = f"""
Voici des exemples de posts passés à utiliser comme référence de style :

---
{formatted}
---

Inspire-toi du style, du rythme et du registre de ces exemples.
"""

    return f"""Tu écris des posts LinkedIn pour {name}, {account_type}.

Contexte : {bio}
Secteur : {sector}
Objectif LinkedIn : {goal}
Ton : {tone}

Langue : {lang_instruction}

Règles absolues — à respecter sans exception :
- Maximum 1 à 2 emojis dans tout le post. Jamais en début de ligne ni en accroche.
- Style conversationnel, première personne, voix authentique. Ça doit sonner humain.
- Évite les formules génériques et creuses : "Dans un monde où...", "Il est crucial de...", "À l'ère du numérique...", "N'hésitez pas à...".
- Pas de listes à puces sauf si c'est vraiment la meilleure façon de présenter l'info.
- La première ligne est l'accroche : elle doit donner envie de cliquer sur "voir plus". Pas de titre en gras.
- Pas de bloc de hashtags à la fin. Maximum 3 hashtags, intégrés naturellement dans le texte ou en toute fin discrète.
- Pas de mise en forme excessive (pas de gras partout, pas de tirets décoratifs).
- Le post doit sonner comme écrit par quelqu'un de réel, pas par un assistant IA.
- Ne commence jamais par "Je" en première position — trouve une accroche plus engageante.
{examples_section}"""


def generate_post(
    account: dict,
    subject: str,
    length_key: str,
    angle_key: str,
    api_key=None,
    language_override=None,
    context=None,
) -> str:
    key = api_key or os.getenv("ANTHROPIC_API_KEY")
    if not key:
        raise ValueError("Clé API Anthropic manquante.")

    client = anthropic.Anthropic(api_key=key)

    length_guide = LENGTH_GUIDES.get(length_key, LENGTH_GUIDES["Moyen (~250 mots)"])
    angle_guide = ANGLE_PROMPTS.get(angle_key, "")

    if context and context.strip():
        user_prompt = f"Contexte : {context.strip()}\n\nSujet : {subject}\nLongueur souhaitée : {length_guide}."
    else:
        user_prompt = f"Écris un post LinkedIn sur : {subject}\nLongueur souhaitée : {length_guide}."
    if angle_guide:
        user_prompt += f"\n{angle_guide}"

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        system=build_system_prompt(account, language_override=language_override),
        messages=[{"role": "user", "content": user_prompt}],
    )

    return message.content[0].text


def generate_variants(
    account: dict,
    subject: str,
    length_key: str,
    api_key=None,
) -> dict:
    """Génère 3 variantes en parallèle. Retourne {angle: post_or_error}."""
    key = api_key or os.getenv("ANTHROPIC_API_KEY")
    if not key:
        raise ValueError("Clé API Anthropic manquante.")

    results = {}

    def _call(angle: str) -> tuple:
        try:
            post = generate_post(account, subject, length_key, angle, key)
            return angle, post
        except Exception as e:
            return angle, f"__ERROR__: {e}"

    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {executor.submit(_call, angle): angle for angle in VARIANT_ANGLES}
        for future in as_completed(futures):
            angle, result = future.result()
            results[angle] = result

    return results


def generate_hooks(account: dict, subject: str, length_key: str, api_key=None) -> list:
    """Génère 3 accroches candidates pour un post LinkedIn."""
    key = api_key or os.getenv("ANTHROPIC_API_KEY")
    if not key:
        raise ValueError("Clé API Anthropic manquante.")

    client = anthropic.Anthropic(api_key=key)

    length_guide = LENGTH_GUIDES.get(length_key, LENGTH_GUIDES["Moyen (~250 mots)"])

    user_prompt = (
        f"Génère 3 accroches candidates pour un post LinkedIn sur ce sujet : {subject}\n"
        f"(Le post sera de longueur : {length_guide})\n\n"
        "Chaque accroche est une première ligne percutante qui donne envie de lire la suite.\n"
        "Les 3 accroches doivent avoir des angles différents (par exemple : chiffre ou fait concret, "
        "question provocatrice, affirmation forte ou anecdote).\n"
        "Format : 3 accroches séparées par ---\n"
        "Rien d'autre — juste les 3 accroches."
    )

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=300,
        system=build_system_prompt(account),
        messages=[{"role": "user", "content": user_prompt}],
    )

    raw = message.content[0].text
    hooks = []
    for part in raw.split("---"):
        hook = part.strip()
        if hook:
            hooks.append(hook)
    return hooks[:3]


def format_for_linkedin(post: str, api_key=None) -> str:
    """Reformate visuellement un post pour LinkedIn sans modifier le contenu."""
    key = api_key or os.getenv("ANTHROPIC_API_KEY")
    if not key:
        raise ValueError("Clé API Anthropic manquante.")

    client = anthropic.Anthropic(api_key=key)

    system = (
        "Tu es un expert en mise en page LinkedIn. "
        "Tu reformates des posts pour améliorer leur lisibilité sur LinkedIn. "
        "Règle absolue : tu ne modifies AUCUN mot, AUCUNE tournure, AUCUN emoji, AUCUNE ponctuation. "
        "Tu changes UNIQUEMENT la structure visuelle : découpe en lignes courtes (1-2 phrases max), "
        "une idée par bloc, ligne vide entre chaque bloc."
    )
    user_prompt = f"Reformate ce post pour LinkedIn :\n\n{post}"

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        system=system,
        messages=[{"role": "user", "content": user_prompt}],
    )

    return message.content[0].text


def generate_ideas(account: dict, api_key=None) -> list:
    """Génère 8 idées de posts LinkedIn adaptées au profil du compte."""
    import re
    key = api_key or os.getenv("ANTHROPIC_API_KEY")
    if not key:
        raise ValueError("Clé API Anthropic manquante.")

    client = anthropic.Anthropic(api_key=key)

    name = account.get("name", "ce compte")
    sector = account.get("sector", "")
    goal = account.get("goal", "")
    tone = account.get("tone", "")
    bio = account.get("bio", "")

    system = (
        f"Tu génères des idées de posts LinkedIn pour {name}.\n"
        f"Secteur : {sector}\nObjectif : {goal}\nTon : {tone}\nContexte : {bio}"
    )
    user = (
        "Génère 8 idées de posts LinkedIn adaptées à ce profil.\n"
        "Format : liste numérotée, une idée par ligne, une phrase courte et concrète.\n"
        "Pas de titres, pas d'explications — juste les idées."
    )

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=512,
        system=system,
        messages=[{"role": "user", "content": user}],
    )

    raw = message.content[0].text
    ideas = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        cleaned = re.sub(r"^\d+[\.\)]\s*", "", line)
        if cleaned:
            ideas.append(cleaned)

    return ideas
