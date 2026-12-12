from test_classification_batch import Inbox


def test_the_tags_route_lists_the_suggestible_tree_marking_the_ones_with_children(
    make_client, app_dirs
) -> None:
    inbox = Inbox(app_dirs)
    inbox.save_config()
    client = make_client()

    response = client.get("/api/library/tags")

    assert response.json() == [
        {"path": "Evento/Aniversário", "has_children": False},
        {"path": "Evento/Natal", "has_children": False},
        {"path": "Lugar/Praia", "has_children": False},
    ]


def test_the_tags_route_without_the_digikam_database_says_to_configure_it(
    make_client, app_dirs
) -> None:
    inbox = Inbox(app_dirs)
    inbox.save_config(digikam=False)
    client = make_client()

    response = client.get("/api/library/tags")

    assert response.status_code == 400
    assert "Configuração" in response.json()["detail"]
