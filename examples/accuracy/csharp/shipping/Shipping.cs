// Accuracy fixture: shipping service (C#).
using MassTransit;
using RabbitMQ.Client;

namespace Acc.Shipping;

public static class ShippingRates
{
    public const string Default = "standard";
}

public class ShippingListener(IChannel channel) : IConsumer<Acc.Orders.OrderPlaced>
{
    public async Task Listen(IAsyncBasicConsumer listener)
    {
        await channel.QueueBindAsync(queue: "shipping", exchange: "acc", routingKey: "order.shipped");
        await channel.BasicConsumeAsync(queue: "shipping", autoAck: false, consumer: listener); // ACC[cs-sub-rabbit] ACC[cs-sub-direct]
    }

    public Task Consume(ConsumeContext<Acc.Orders.OrderPlaced> context) => Task.CompletedTask; // ACC[cs-sub-masstransit]
}
