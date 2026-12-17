using Microsoft.AspNetCore.Mvc;
using MassTransit;
using RabbitMQ.Client;
using Pilot.Contracts;
using System.Text;

namespace Pilot.Billing;

[ApiController]
[Route("api/billing")]
public class BillingController(HttpClient http, IChannel channel)
    : ControllerBase, IConsumer<NotificationSent>
{
    [HttpGet("status")]
    public Task<string> Status() => http.GetStringAsync("https://payments.test/status");

    public async Task Consume(ConsumeContext<NotificationSent> context)
    {
        var currency = context.Message.Currency;
        await context.Publish(new ReportReady(currency));
        await channel.BasicPublishAsync(exchange: "", routingKey: "refunds.check",
            mandatory: false, body: Encoding.UTF8.GetBytes(currency));
    }
}
