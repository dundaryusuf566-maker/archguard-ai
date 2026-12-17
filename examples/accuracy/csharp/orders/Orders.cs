// Accuracy fixture: orders service (C#).
using MassTransit;
using RabbitMQ.Client;
using Acc.Shipping; // ACC[cs-import-shipping]
using System.Text;

namespace Acc.Orders;

public record OrderPlaced(string Id);

public class OrdersService(HttpClient http, IChannel channel, IPublishEndpoint bus)
{
    const string Created = "order.created";

    public async Task Place(string order)
    {
        await channel.BasicPublishAsync(exchange: "acc", routingKey: "order.shipped", mandatory: false, body: Encoding.UTF8.GetBytes(order)); // ACC[cs-pub-literal]
        await channel.BasicPublishAsync(exchange: "acc", routingKey: Created, mandatory: false, body: Encoding.UTF8.GetBytes(order)); // ACC[cs-pub-constant]
        await bus.Publish(new OrderPlaced(order + ShippingRates.Default)); // ACC[cs-pub-masstransit]
        await http.GetStringAsync("https://shipping.acc/quote"); // ACC[cs-http-literal]
    }

    public async Task Forward(string key, string url, string order)
    {
        await channel.BasicPublishAsync(exchange: "acc", routingKey: key, mandatory: false, body: Encoding.UTF8.GetBytes(order)); // ACC[cs-pub-dynamic]
        await http.GetStringAsync(url); // ACC[cs-http-dynamic]
    }

    // await http.GetStringAsync("https://commented.acc/x"); ACC[cs-decoy-comment]
    public string Audit() => "channel.BasicPublishAsync(\"urn:acc:Decoy:v1\") https://decoy.acc/x"; // ACC[cs-decoy-string]
}
