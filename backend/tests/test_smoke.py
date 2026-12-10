from backend.lambdas.create_charge.handler import handler


def test_handler_responds():
    assert handler({}, None)["statusCode"] == 200
