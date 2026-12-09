"""Curated skill lexicon and phrase matcher.

The matcher is deliberately transparent: a skill is reported only when its
name (or a listed alias) appears in the text as a standalone phrase. No
embeddings, no guessing - every extracted skill can be pointed to in the
source text, which is what makes the extraction explainable in an interview.
"""

import re

SKILL_GROUPS = {
    "Programming languages": [
        "Python", "JavaScript", "TypeScript", "Java", "C++", "C#", "C", "Go",
        "Rust", "Kotlin", "Swift", "PHP", "Ruby", "R", "Scala", "MATLAB", "Dart", "SQL",
    ],
    "Frontend": [
        "React", "Next.js", "Vue", "Nuxt", "Angular", "Svelte", "HTML", "CSS",
        "Tailwind", "Tailwind CSS", "Bootstrap", "Sass", "Redux", "Vite", "Webpack",
        "jQuery", "Material UI", "Chakra UI", "Framer Motion", "React Native", "Flutter",
    ],
    "Backend": [
        "Node.js", "Express", "Express.js", "FastAPI", "Django", "Flask", "Spring",
        "Spring Boot", ".NET", "ASP.NET", "Laravel", "Rails", "GraphQL", "REST API",
        "gRPC", "Microservices", "WebSockets", "OAuth", "JWT", "Celery", "Full Stack",
    ],
    "Data & ML": [
        "Machine Learning", "Deep Learning", "NLP", "Natural Language Processing",
        "Computer Vision", "TensorFlow", "PyTorch", "Keras", "scikit-learn", "XGBoost",
        "LightGBM", "Pandas", "NumPy", "SciPy", "Matplotlib", "Seaborn", "Plotly",
        "OpenCV", "Hugging Face", "Transformers", "LangChain", "LLM",
        "spaCy", "NLTK",
        "Generative AI", "GenAI", "RAG", "Prompt Engineering", "Fine-tuning",
        "Feature Engineering", "MLOps", "MLflow", "Data Analysis", "Data Science",
        "Statistics", "A/B Testing", "Recommender Systems", "Time Series",
        "Spark", "PySpark", "Hadoop", "Airflow", "ETL", "dbt", "Power BI", "Tableau",
        "Excel", "Looker", "Kafka", "Data Engineering", "BigQuery", "Snowflake",
    ],
    "Databases": [
        "PostgreSQL", "MySQL", "SQLite", "MongoDB", "Redis", "DynamoDB", "Cassandra",
        "Elasticsearch", "Oracle", "SQL Server", "Firebase", "Supabase", "Neo4j",
        "MariaDB", "NoSQL",
    ],
    "Cloud & DevOps": [
        "AWS", "Azure", "GCP", "Google Cloud", "Docker", "Kubernetes", "Terraform",
        "CI/CD", "Jenkins", "GitHub Actions", "GitLab CI", "Linux", "Bash", "Nginx",
        "Serverless", "Lambda", "EC2", "S3", "CloudFormation", "Ansible", "Vercel",
        "Netlify", "Render", "Heroku", "Cloudflare",
    ],
    "Testing & quality": [
        "Pytest", "Jest", "Mocha", "Cypress", "Playwright", "Selenium", "JUnit",
        "Unit Testing", "Integration Testing", "TDD", "Test Automation", "Postman",
    ],
    "Tools & practices": [
        "Git", "GitHub", "GitLab", "Bitbucket", "Jira", "Confluence", "Agile",
        "Scrum", "Kanban", "Figma", "Swagger", "OpenAPI", "VS Code", "Jupyter",
        "Code Review", "System Design", "Data Structures", "Algorithms", "OOP",
        "Design Patterns", "Debugging",
    ],
    "Soft skills": [
        "Communication", "Teamwork", "Leadership", "Problem Solving",
        "Time Management", "Collaboration", "Adaptability", "Critical Thinking",
        "Attention to Detail", "Ownership", "Mentoring",
    ],
}

# Aliases that should count as the canonical skill (lowercased matching).
ALIASES = {
    "nodejs": "Node.js", "node js": "Node.js",
    "reactjs": "React", "react.js": "React", "react js": "React",
    "vuejs": "Vue", "vue.js": "Vue", "nextjs": "Next.js", "next js": "Next.js",
    "expressjs": "Express", "express.js": "Express", "express js": "Express",
    "javascript (js)": "JavaScript",
    "py": "Python", "python3": "Python",
    "sklearn": "scikit-learn", "scikit learn": "scikit-learn",
    "postgres": "PostgreSQL", "mongo": "MongoDB",
    "amazon web services": "AWS", "aws cloud": "AWS",
    "google cloud platform": "GCP", "gcloud": "GCP",
    "ms azure": "Azure", "microsoft azure": "Azure",
    "natural language processing (nlp)": "NLP",
    "machine learning (ml)": "Machine Learning",
    "artificial intelligence": "AI", "gen ai": "GenAI",
    "lang chain": "LangChain", "huggingface": "Hugging Face",
    "ci cd": "CI/CD", "cicd": "CI/CD",
    "tailwindcss": "Tailwind CSS", "tailwind": "Tailwind CSS",
    "restful": "REST API", "rest api": "REST API",
    "rest apis": "REST API", "restful api": "REST API", "restful apis": "REST API",
    "github actions": "GitHub Actions", "gh actions": "GitHub Actions",
    "k8s": "Kubernetes", "react native": "React Native",
    "vue js": "Vue", "angular js": "Angular", "angularjs": "Angular",
    "jquery": "jQuery", "py torch": "PyTorch", "tensor flow": "TensorFlow",
    "powerbi": "Power BI", "ms excel": "Excel", "microsoft excel": "Excel",
    "data structures and algorithms": "Data Structures", "dsa": "Data Structures",
    "object oriented programming": "OOP", "oops": "OOP",
    "spacy": "spaCy", "full-stack": "Full Stack", "fullstack": "Full Stack",
    "full stack development": "Full Stack", "nltk": "NLTK",
    "llms": "LLM", "mentorship": "Mentoring", "mentor": "Mentoring",
}

# Words that are also ordinary English (or short abbreviations of other words).
# They only count as a skill in their exact technical spelling, so "go through
# the logs", "express ideas", "500 ml" or "the rest of the team" are not skills.
CASE_SENSITIVE = {
    "Go", "Rust", "Swift", "Spring", "Express", "Render", "R", "C", "Lambda",
}
CASE_SENSITIVE_ALIASES = {
    "REST": "REST API", "Node": "Node.js", "ML": "Machine Learning",
    "JS": "JavaScript", "TS": "TypeScript",
}
# "Spring" is not a skill before semester/term words, and "R" is not one in "R&D".
NEGATIVE_AFTER = {"Spring", "R", "C"}
# HTML5 and CSS3 are the same skills with a version digit.
VERSIONED = {"HTML", "CSS"}

_WORD = r"(?<![A-Za-z0-9+#.]){}(?![A-Za-z0-9+#])"


def _compile(phrase: str, exact_case: bool = False) -> re.Pattern:
    pattern = _WORD.format(re.escape(phrase))
    if phrase in VERSIONED:
        pattern = r"(?<![A-Za-z0-9+#.])" + re.escape(phrase) + r"\d?(?![A-Za-z0-9+#])"
    if phrase in NEGATIVE_AFTER:
        if phrase == "Spring":
            pattern += r"(?!\s+(?:semester|term|season|break|cohort|intake|batch))"
        elif phrase == "R":
            pattern += r"(?!\s*&)"
        else:  # "C-level", "C suite", "Vitamin C"
            pattern = r"(?<!Vitamin )" + pattern + r"(?![-\s]*(?:level|suite))"
    return re.compile(pattern, 0 if exact_case else re.IGNORECASE)


_PATTERNS: list[tuple[str, re.Pattern]] = []
for group, skills in SKILL_GROUPS.items():
    for skill in skills:
        _PATTERNS.append((skill, _compile(skill, skill in CASE_SENSITIVE)))
for alias, canonical in ALIASES.items():
    _PATTERNS.append((canonical, _compile(alias)))
for alias, canonical in CASE_SENSITIVE_ALIASES.items():
    _PATTERNS.append((canonical, _compile(alias, True)))

_GROUP_OF = {skill: group for group, skills in SKILL_GROUPS.items() for skill in skills}


# "No Java or C# experience needed": the skills named inside are not asked for.
# The span stops at commas and sentence ends so "No degree required, Python
# experience needed" still reports Python.
_NOT_REQUIRED = re.compile(
    r"\b(?:no|without)\b[^.;,!?\n]{0,80}?\b(?:experience|knowledge|background)\b"
    r"(?:\s+(?:is\s+|are\s+)?(?:needed|required|necessary|expected))?", re.IGNORECASE)


def clean_for_matching(text: str) -> str:
    """Text with "no X experience needed" spans blanked, same length rules as matching."""
    return _NOT_REQUIRED.sub(" ", text)


def match_spans(text: str) -> list[tuple[str, int, int]]:
    """Canonical skill mentions with their positions, after the same filters.

    Pass text already run through clean_for_matching when you need positions
    that line up with the cleaned text (the priority pass does this).
    """
    text = clean_for_matching(text)
    spans = []  # (canonical, start, end)
    for canonical, pattern in _PATTERNS:
        for m in pattern.finditer(text):
            spans.append((canonical, m.start(), m.end()))
    kept = []
    for canonical, a, b in spans:
        inside_longer = any(
            c2 != canonical and a2 <= a and b <= b2 and (b2 - a2) > (b - a)
            for c2, a2, b2 in spans)
        if not inside_longer:
            kept.append((canonical, a, b))
    return kept


def extract_skills(text: str) -> dict[str, list[str]]:
    """Return {group: [skills]} found in the text, deduped, in lexicon order.

    A match that sits entirely inside a longer match of a different skill is
    dropped, so "GitHub Actions" does not also report "GitHub" and "Spring
    Boot" does not also report "Spring". The shorter skill still counts when
    it appears on its own elsewhere in the text.
    """
    kept = {canonical for canonical, _a, _b in match_spans(text)}
    found: dict[str, list[str]] = {}
    for canonical, _pattern in _PATTERNS:
        if canonical in kept:
            group = _GROUP_OF.get(canonical, "Other")
            bucket = found.setdefault(group, [])
            if canonical not in bucket:
                bucket.append(canonical)
    return found


def flat_skills(grouped: dict[str, list[str]]) -> list[str]:
    return [s for skills in grouped.values() for s in skills]
