// getProvisioningStats forwards window, provider_name and template_id.

using System.Net;
using System.Net.Sockets;
using System.Text;
using FINOS.OpenResourceBroker;
using FINOS.OpenResourceBroker.Transport;
using Xunit;

namespace UnitTests;

public class ProvisioningStatsTests
{
    [Fact]
    public async Task Filters_Are_Sent_As_Query_And_Omitted_When_Unset()
    {
        using var listener = new Socket(AddressFamily.InterNetwork, SocketType.Stream, ProtocolType.Tcp);
        listener.Bind(new IPEndPoint(IPAddress.Loopback, 0));
        listener.Listen(2);
        var port = ((IPEndPoint)listener.LocalEndPoint!).Port;

        var serve = Task.Run(async () =>
        {
            var seen = new List<string>();
            for (var i = 0; i < 2; i++)
            {
                using var conn = await listener.AcceptAsync();
                using var stream = new NetworkStream(conn);
                var buf = new byte[8192];
                var n = await stream.ReadAsync(buf);
                seen.Add(Encoding.ASCII.GetString(buf, 0, n).Split("\r\n")[0]);
                var payload = Encoding.UTF8.GetBytes("{}");
                var head = Encoding.ASCII.GetBytes(
                    "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n" +
                    $"Content-Length: {payload.Length}\r\nConnection: close\r\n\r\n");
                await stream.WriteAsync(head);
                await stream.WriteAsync(payload);
            }
            return seen;
        });

        await using var client = await OrbClient.CreateAsync(new ClientConfig
        {
            BaseUrl = $"http://127.0.0.1:{port}",
            Retry = new RetryConfig { MaxRetries = 0 },
        });

        await client.GetProvisioningStatsAsync("24h", "aws-prod", "tpl-1");
        await client.GetProvisioningStatsAsync();

        var lines = await serve;
        Assert.Contains("window=24h", lines[0]);
        Assert.Contains("provider_name=aws-prod", lines[0]);
        Assert.Contains("template_id=tpl-1", lines[0]);
        Assert.StartsWith("GET /api/v1/stats/provisioning ", lines[1]);
    }
}
