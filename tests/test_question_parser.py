from src.question_parser import extract_questions, _strip_page_noise, _split_alternatives
from src.schemas import PageExtraction


def test_extract_questions_detects_standard_question() -> None:
    pages = [
        PageExtraction(
            page_number=1,
            text=(
                "Questao 01\n"
                "Qual e a capital do Brasil?\n"
                "A Rio de Janeiro\n"
                "B Brasilia\n"
                "C Sao Paulo\n"
                "D Salvador\n"
                "E Curitiba\n"
            ),
            char_count=120,
        )
    ]

    questions = extract_questions(pages)

    assert len(questions) == 1
    assert questions[0].question_number == 1
    assert len(questions[0].alternatives) == 5
    assert questions[0].confidence == 1.0


def test_extract_questions_handles_missing_alternatives() -> None:
    pages = [
        PageExtraction(
            page_number=1,
            text="QUESTAO 12\nTexto do enunciado sem alternativas detectaveis.",
            char_count=64,
        )
    ]

    questions = extract_questions(pages)

    assert len(questions) == 1
    assert questions[0].question_number == 12
    assert questions[0].alternatives == []
    assert questions[0].confidence < 1.0


def test_extract_questions_deduplicates_repeated_numbers() -> None:
    pages = [
        PageExtraction(
            page_number=1,
            text=(
                "Questao 01\n"
                "Enunciado em ingles\n"
                "A Opt1\nB Opt2\nC Opt3\nD Opt4\nE Opt5\n"
                "Questao 01\n"
                "Enunciado em espanhol\n"
                "A Opcion1\nB Opcion2\nC Opcion3\nD Opcion4\nE Opcion5\n"
            ),
            char_count=220,
        )
    ]

    questions = extract_questions(pages)

    assert len(questions) == 1
    assert questions[0].question_number == 1
    assert "ingles" in questions[0].raw_block


def test_portuguese_article_not_captured_as_alternative() -> None:
    """Linha 'A enorme...' (artigo português) no statement não vira alternativa A."""
    pages = [
        PageExtraction(
            page_number=1,
            text=(
                "Questao 92\n"
                "A enorme quantidade de residuos gerados pelo consumo.\n"
                "Esses polimeros tem grandes vantagens.\n"
                "A nao sao toxicos.\n"
                "B nao precisam ser reciclados.\n"
                "C nao causam poluicao ambiental.\n"
                "D sao degradados em tempo menor.\n"
                "E apresentam propriedades mecanicas semelhantes.\n"
            ),
            char_count=300,
        )
    ]

    questions = extract_questions(pages)

    assert len(questions) == 1
    q = questions[0]
    assert q.question_number == 92
    assert len(q.alternatives) == 5
    # O enunciado deve conter "A enorme", não estar vazio
    assert "enorme" in q.statement
    # A alternativa A deve ser "nao sao toxicos", não o enunciado
    alt_a = next(a for a in q.alternatives if a.label == "A")
    assert "toxicos" in alt_a.text
    assert q.confidence == 1.0


def test_page_noise_stripped_from_alternatives() -> None:
    """Cabeçalho de página e barcode não aparecem no texto das alternativas."""
    pages = [
        PageExtraction(
            page_number=1,
            text=(
                "Questao 98\n"
                "Enunciado da questao.\n"
                "A primeira opcao.\n"
                "B segunda opcao.\n"
                "C terceira opcao.\n"
                "D quarta opcao.\n"
                "E quinta opcao.\n"
                "CN - 2° dia | Caderno 7 - AZUL - Pagina 5\n"
                "*020725AZ5*\n"
            ),
            char_count=200,
        )
    ]

    questions = extract_questions(pages)

    assert len(questions) == 1
    q = questions[0]
    assert len(q.alternatives) == 5
    alt_e = next(a for a in q.alternatives if a.label == "E")
    assert "CN" not in alt_e.text
    assert "020725" not in alt_e.text
    assert "quinta" in alt_e.text


def test_figure_question_returns_empty_alternatives() -> None:
    """Questão onde alternativas são diagramas (letra sozinha na linha) retorna []."""
    pages = [
        PageExtraction(
            page_number=1,
            text=(
                "Questao 93\n"
                "Qual dos esquemas indica corretamente?\n"
                "A\n"
                "Amperimetro\n"
                "Bateria\n"
                "B\n"
                "Bateria\n"
                "Amperimetro\n"
                "C\n"
                "Circuito\n"
            ),
            char_count=150,
        )
    ]

    questions = extract_questions(pages)

    assert len(questions) == 1
    assert questions[0].alternatives == []
    assert "esquemas" in questions[0].statement
