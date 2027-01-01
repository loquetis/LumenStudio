using System.Net;
using System.Text;
using LumenStudio.Core;

namespace LumenStudio.Tests;

public class EngineClientTests
{
    [Fact]
    public async Task Client_sends_launch_token_and_reads_health()
    {
        var handler = new FakeHandler();
        var client = new EngineClient("http://127.0.0.1:9", "secret-token", handler);
        var health = await client.HealthAsync();
        Assert.NotNull(health);
        Assert.Equal("2.0.0", health!.Version);
        Assert.Equal("secret-token", handler.LastToken);
        Assert.Contains("token=secret-token", client.MediaUrl(@"C:\out\fox.png"));
    }

    [Fact]
    public async Task Client_reads_queue_snapshot()
    {
        var handler = new FakeHandler();
        var client = new EngineClient("http://127.0.0.1:9", "secret-token", handler);
        var queue = await client.JobsAsync();
        Assert.NotNull(queue);
        Assert.Equal("running", queue!.Running!.Status);
        Assert.Equal(12, queue.Running.ElapsedSeconds);
    }

    private sealed class FakeHandler : HttpMessageHandler
    {
        public string? LastToken { get; private set; }

        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
        {
            LastToken = request.Headers.TryGetValues("X-Lumen-Token", out var values) ? values.First() : null;
            var path = request.RequestUri!.AbsolutePath;
            var json = path switch
            {
                "/api/health" => """{"ok":true,"version":"2.0.0","name":"Lumen Studio"}""",
                "/api/jobs" => """{"paused":false,"queued_count":0,"running":{"id":1,"title":"Image","status":"running","progress":0.5,"elapsed_seconds":12,"remaining_seconds":8,"estimate_seconds":20,"output_paths":[]},"jobs":[]}""",
                _ => """{"ok":true}""",
            };
            return Task.FromResult(new HttpResponseMessage(HttpStatusCode.OK)
            {
                Content = new StringContent(json, Encoding.UTF8, "application/json"),
            });
        }
    }
}
