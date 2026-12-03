"""Filing an article under our topics from its source tags and the words in its title.

These are heuristics, so they err towards precision: a tag or whole word has to match
exactly, which means some relevant articles get no topic rather than the wrong one.
"""
import re

from .topics import TOPICS

# Source tags (lower-case, letters and digits only) for each topic.
TAGS_BY_TOPIC = {
    'web': (
        'web', 'webdev', 'javascript', 'js', 'typescript', 'css', 'html', 'react', 'vue',
        'angular', 'svelte', 'nextjs', 'nodejs', 'node', 'frontend', 'browsers', 'webassembly', 'wasm', 'laravel',
    ),
    'python': ('python', 'django', 'flask', 'fastapi', 'pandas', 'numpy', 'pytest'),
    'devops': (
        'devops', 'docker', 'kubernetes', 'k8s', 'cicd', 'aws', 'azure', 'gcp', 'cloud', 'terraform',
        'ansible', 'sre', 'containers', 'observability', 'monitoring', 'serverless', 'sysadmin', 'nix', 'nixos',
    ),
    'databases': (
        'databases', 'database', 'sql', 'postgres', 'postgresql', 'mysql', 'sqlite', 'mongodb',
        'redis', 'nosql', 'orm', 'dba',
    ),
    'security': (
        'security', 'cybersecurity', 'infosec', 'privacy', 'cryptography', 'encryption',
        'vulnerability', 'cve', 'malware', 'appsec', 'pentesting', 'owasp',
    ),
    'ai': (
        'ai', 'artificialintelligence', 'machinelearning', 'ml', 'deeplearning', 'llm', 'llms',
        'chatgpt', 'openai', 'nlp', 'datascience', 'generativeai', 'genai', 'neuralnetworks',
    ),
    'career': (
        'career', 'careers', 'careeradvice', 'jobs', 'hiring', 'interview', 'interviews',
        'resume', 'cv', 'salary', 'freelance', 'remotework', 'mentorship',
    ),
}

# Whole words or phrases in a title (lower-case) for each topic.
# Deliberately absent: a bare 'model' or 'mistral' (the AI company, but also a crash simulator) would
# catch unrelated titles, and programming-language or networking tags are not one of these topics.
TITLE_WORDS_BY_TOPIC = {
    'web': (
        'javascript', 'typescript', 'css', 'html', 'react', 'vue', 'angular', 'svelte', 'next.js',
        'node.js', 'frontend', 'front-end', 'web app', 'webassembly', 'wasm', 'laravel',
    ),
    'python': ('python', 'django', 'flask', 'fastapi', 'pandas', 'numpy', 'pytest'),
    'devops': ('docker', 'kubernetes', 'k8s', 'devops', 'ci/cd', 'terraform', 'ansible', 'sre', 'nixos'),
    'databases': (
        'postgres', 'postgresql', 'mysql', 'sqlite', 'mongodb', 'redis', 'sql', 'nosql',
        'database', 'databases',
    ),
    'security': (
        'security', 'vulnerability', 'vulnerabilities', 'cve', 'malware', 'ransomware', 'exploit',
        'encryption', 'zero-day', 'phishing', 'infosec', 'cybersecurity', 'breach',
        'cryptography', 'post-quantum', 'firewall',
    ),
    'ai': (
        'ai', 'llm', 'llms', 'gpt', 'chatgpt', 'openai', 'copilot', 'machine learning',
        'deep learning', 'neural network', 'neural networks', 'generative ai',
        'open-weight', 'open weight', 'deepseek', 'mixture-of-experts',
    ),
    'career': ('career', 'careers', 'interview', 'interviews', 'resume', 'hiring', 'salary', 'layoffs'),
}

TAG_TOPICS = {tag: slug for slug, tags in TAGS_BY_TOPIC.items() for tag in tags}

# A word is whole when no letter or digit sits directly beside it ("ai" is not in "said").
TITLE_PATTERNS = {
    slug: re.compile(r'(?<![a-z0-9])(?:' + '|'.join(re.escape(word) for word in words) + r')(?![a-z0-9])')
    for slug, words in TITLE_WORDS_BY_TOPIC.items()
}


def _tag_key(tag):
    return re.sub(r'[^a-z0-9]', '', str(tag).lower())


def classify(tags, title):
    """The topic slugs that fit, in the standard topic order. Often empty."""
    found = {TAG_TOPICS[key] for tag in tags or () if tag and (key := _tag_key(tag)) in TAG_TOPICS}
    text = (title or '').lower()
    found |= {slug for slug, pattern in TITLE_PATTERNS.items() if pattern.search(text)}
    return [slug for slug, _ in TOPICS if slug in found]
