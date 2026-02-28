def pytest_addoption(parser):
    parser.addoption(
        "--pdf",
        action="store",
        default=None,
        help="Caminho do PDF real para testes de integração.",
    )
    parser.addoption(
        "--out",
        action="store",
        default=None,
        help="Diretório de saída para testes de integração.",
    )
