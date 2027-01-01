using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Text;
using System.Text.Json;

namespace LumenStudio.Core;

public sealed class EngineClient
{
    private readonly HttpClient _http;
    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true,
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
    };
    public string BaseUrl { get; }
    public string Token { get; }

    public EngineClient(string baseUrl, string token, HttpMessageHandler? handler = null)
    {
        BaseUrl = baseUrl.TrimEnd('/');
        Token = token;
        _http = handler == null ? new HttpClient() : new HttpClient(handler);
        _http.Timeout = TimeSpan.FromMinutes(5);
        _http.DefaultRequestHeaders.Add("X-Lumen-Token", token);
        _http.DefaultRequestHeaders.Accept.Add(new MediaTypeWithQualityHeaderValue("application/json"));
    }

    public string MediaUrl(string path) => $"{BaseUrl}/api/media?path={Uri.EscapeDataString(path)}&token={Uri.EscapeDataString(Token)}";
    public string ThumbUrl(string path) => $"{BaseUrl}/api/thumb?path={Uri.EscapeDataString(path)}&token={Uri.EscapeDataString(Token)}";

    public Task<HealthDto?> HealthAsync(CancellationToken ct = default) => GetAsync<HealthDto>("/api/health", ct);
    public Task<GpuDto?> GpuAsync(CancellationToken ct = default) => GetAsync<GpuDto>("/api/gpu", ct);
    public Task<QueueDto?> JobsAsync(CancellationToken ct = default) => GetAsync<QueueDto>("/api/jobs", ct);
    public Task<JsonElement> DashboardAsync(CancellationToken ct = default) => GetElementAsync("/api/dashboard", ct);
    public Task<JsonElement> SettingsAsync(CancellationToken ct = default) => GetElementAsync("/api/settings", ct);
    public Task<JsonElement> LibraryAsync(CancellationToken ct = default) => GetElementAsync("/api/library", ct);
    public Task<JsonElement> LibraryAsync(string search, CancellationToken ct = default) =>
        GetElementAsync($"/api/library?search={Uri.EscapeDataString(search ?? "")}", ct);
    public Task<JsonElement> AutoVideoAsync(int jobId, CancellationToken ct = default) =>
        GetElementAsync($"/api/autovideo/{jobId}", ct);
    public Task<JsonElement> ModelsAsync(CancellationToken ct = default) => GetElementAsync("/api/models", ct);
    public Task<JsonElement> ProjectsAsync(CancellationToken ct = default) => GetElementAsync("/api/projects", ct);
    public Task<JsonElement> LogsAsync(string source = "all", string? search = null, string? level = null, CancellationToken ct = default)
    {
        var query = $"/api/logs?source={Uri.EscapeDataString(source)}";
        if (!string.IsNullOrWhiteSpace(search)) query += "&search=" + Uri.EscapeDataString(search);
        if (!string.IsNullOrWhiteSpace(level) && level != "all") query += "&level=" + Uri.EscapeDataString(level);
        return GetElementAsync(query, ct);
    }

    public Task<JsonElement> PostAsync(string path, object? body = null, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Post, path, body, ct);

    public Task<JsonElement> PutSettingsAsync(Dictionary<string, object?> values, CancellationToken ct = default) =>
        SendAsync(HttpMethod.Put, "/api/settings", new { values }, ct);

    public async Task<string> TextAsync(string path, CancellationToken ct = default)
    {
        var json = await GetElementAsync($"/api/assets/text?path={Uri.EscapeDataString(path)}", ct);
        return json.TryGetProperty("text", out var text) ? text.GetString() ?? "" : "";
    }

    public async IAsyncEnumerable<string> EventsAsync([System.Runtime.CompilerServices.EnumeratorCancellation] CancellationToken ct = default)
    {
        using var request = new HttpRequestMessage(HttpMethod.Get, BaseUrl + "/api/events");
        request.Headers.Add("X-Lumen-Token", Token);
        using var response = await _http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, ct);
        response.EnsureSuccessStatusCode();
        await using var stream = await response.Content.ReadAsStreamAsync(ct);
        using var reader = new StreamReader(stream, Encoding.UTF8);
        while (!ct.IsCancellationRequested)
        {
            var line = await reader.ReadLineAsync(ct);
            if (line == null) yield break;
            if (line.StartsWith("data: ", StringComparison.Ordinal))
                yield return line[6..];
        }
    }

    private async Task<T?> GetAsync<T>(string path, CancellationToken ct)
    {
        using var response = await _http.GetAsync(BaseUrl + path, ct);
        response.EnsureSuccessStatusCode();
        return await response.Content.ReadFromJsonAsync<T>(JsonOptions, ct);
    }

    private async Task<JsonElement> GetElementAsync(string path, CancellationToken ct)
    {
        using var response = await _http.GetAsync(BaseUrl + path, ct);
        response.EnsureSuccessStatusCode();
        await using var stream = await response.Content.ReadAsStreamAsync(ct);
        using var doc = await JsonDocument.ParseAsync(stream, cancellationToken: ct);
        return doc.RootElement.Clone();
    }

    private async Task<JsonElement> SendAsync(HttpMethod method, string path, object? body, CancellationToken ct)
    {
        using var request = new HttpRequestMessage(method, BaseUrl + path);
        if (body != null)
            request.Content = JsonContent.Create(body, options: JsonOptions);
        using var response = await _http.SendAsync(request, ct);
        response.EnsureSuccessStatusCode();
        await using var stream = await response.Content.ReadAsStreamAsync(ct);
        using var doc = await JsonDocument.ParseAsync(stream, cancellationToken: ct);
        return doc.RootElement.Clone();
    }
}
