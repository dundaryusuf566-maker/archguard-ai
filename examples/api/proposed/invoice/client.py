from payments.payment_pb2_grpc import PaymentsStub


def lookup(channel, request):
    client = PaymentsStub(channel)
    return client.Lookup(request)
