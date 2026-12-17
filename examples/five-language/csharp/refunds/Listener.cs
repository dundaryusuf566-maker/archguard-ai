using RabbitMQ.Client;
namespace Pilot.Contracts;

public record NotificationSent(string Currency);
public record ReportReady(string Currency);

public class RefundListener(IChannel channel)
{
    public async Task Listen(IAsyncBasicConsumer listener)
    {
        await channel.BasicConsumeAsync(queue: "refunds.check", autoAck: false, consumer: listener);
    }
}
