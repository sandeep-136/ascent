"""Ordinary English words must not be read as skills; exact technical spellings must."""
from app.nlp import skills as lex


def found(text):
    return set(lex.flat_skills(lex.extract_skills(text)))


def test_go_verb_is_not_the_language():
    assert "Go" not in found("You will go through logs and help us go live.")
    assert "Go" in found("Services written in Go and Rust.")


def test_express_and_render_verbs():
    assert not ({"Express", "Render"} & found("express ideas clearly and render charts"))
    assert {"Express", "Render"} <= found("Node with Express, deployed on Render")


def test_spring_semester_vs_framework():
    assert "Spring" not in found("Spring semester start preferred")
    assert "Spring" in found("Java and Spring services")


def test_r_and_d_is_not_r():
    assert "R" not in found("R&D exposure is a plus")
    assert "R" in found("models in R and Python")


def test_short_aliases_need_exact_case():
    assert not ({"REST API", "Node.js", "Machine Learning"} &
                found("the rest of the day, a node of engineers, a 500 ml bottle"))
    assert {"REST API", "Node.js", "Machine Learning"} <= found("REST, Node and ML")


def test_llms_plural_maps_to_llm_and_mentor_to_mentoring():
    assert "LLM" in found("evaluate LLMs")
    assert "LLMs" not in found("evaluate LLMs")
    assert "Mentoring" in found("you will mentor new joiners")


def test_shorter_skill_inside_longer_phrase_is_not_double_counted():
    assert "GitHub" not in found("CI/CD with GitHub Actions")
    assert "GitHub Actions" in found("CI/CD with GitHub Actions")
    assert "Spring" not in found("services in Spring Boot")
    assert "Tailwind" not in found("styled with Tailwind CSS")


def test_shorter_skill_still_counts_when_it_stands_alone_too():
    got = found("Use GitHub for reviews and GitHub Actions for builds")
    assert {"GitHub", "GitHub Actions"} <= got


def _skills(text):
    from app.nlp import skills
    return set(skills.flat_skills(skills.extract_skills(text)))


def test_lambda_function_in_python_is_not_aws_lambda():
    assert _skills("lambda functions and list comprehensions in Python") == {"Python"}
    assert "Lambda" in _skills("Deploy AWS Lambda behind API Gateway")


def test_versioned_html_and_css_count():
    assert {"HTML", "CSS"} <= _skills("HTML5 and CSS3 layouts")


def test_c_level_and_vitamin_c_are_not_the_c_language():
    assert "C" not in _skills("present to C-level executives, the C suite and Vitamin C")
    assert "C" in _skills("firmware in C and C++")


def test_not_required_phrase_drops_named_skills_but_not_later_ones():
    assert _skills("No Java or C# experience needed. We use Kotlin.") == {"Kotlin"}
    assert "Python" in _skills("No degree required, Python experience needed.")
