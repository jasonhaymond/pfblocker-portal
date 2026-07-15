from app.models import NetworkClass
from app.networks import classify_ip


def test_classifies_staff_and_guest_subnets():
    assert (
        classify_ip("192.168.1.44", ("192.168.1.0/24",), ("192.168.3.0/24",)) == NetworkClass.STAFF
    )
    assert (
        classify_ip("192.168.3.44", ("192.168.1.0/24",), ("192.168.3.0/24",)) == NetworkClass.GUEST
    )
    assert (
        classify_ip("10.50.0.1", ("192.168.1.0/24",), ("192.168.3.0/24",)) == NetworkClass.UNKNOWN
    )
