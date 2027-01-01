using System.Diagnostics;
using System.Text.RegularExpressions;

namespace LumenStudio.Core;

public sealed class EngineLaunch
{
    public string FileName { get; init; } = "";
    public string Arguments { get; init; } = "";
    public string WorkingDirectory { get; init; } = "";
    public bool Mock { get; init; }
}

public sealed class ProcessSupervisor : IDisposable
{
    private readonly Func<EngineLaunch, Process> _starter;
    private Process? _process;
    private bool _stopping;
    public string? BaseUrl { get; private set; }
    public string? Token { get; private set; }
    public int RestartCount { get; private set; }
    public event Action? Crashed;

    public ProcessSupervisor(Func<EngineLaunch, Process>? starter = null)
    {
        _starter = starter ?? StartHidden;
    }

    public static ProcessStartInfo HiddenStartInfo(EngineLaunch launch)
    {
        return new ProcessStartInfo
        {
            FileName = launch.FileName,
            Arguments = launch.Arguments,
            WorkingDirectory = launch.WorkingDirectory,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
        };
    }

    private static Process StartHidden(EngineLaunch launch)
    {
        var process = new Process { StartInfo = HiddenStartInfo(launch), EnableRaisingEvents = true };
        process.Start();
        return process;
    }

    public async Task StartAsync(EngineLaunch launch, CancellationToken ct = default)
    {
        _stopping = false;
        _process = _starter(launch);
        _process.EnableRaisingEvents = true;
        _process.Exited += (_, _) =>
        {
            if (_stopping) return;
            Crashed?.Invoke();
        };
        var ready = await WaitForReadyAsync(_process, ct);
        BaseUrl = $"http://127.0.0.1:{ready.port}";
        Token = ready.token;
    }

    public async Task RestartAsync(EngineLaunch launch, CancellationToken ct = default)
    {
        Stop();
        RestartCount++;
        await StartAsync(launch, ct);
    }

    public void Stop()
    {
        _stopping = true;
        try
        {
            if (_process is { HasExited: false })
            {
                _process.Kill(entireProcessTree: true);
                _process.WaitForExit(4000);
            }
        }
        catch
        {
            // The engine may already have exited.
        }
    }

    public void Dispose() => Stop();

    private static async Task<(int port, string token)> WaitForReadyAsync(Process process, CancellationToken ct)
    {
        var deadline = DateTime.UtcNow.AddSeconds(25);
        while (DateTime.UtcNow < deadline)
        {
            ct.ThrowIfCancellationRequested();
            if (process.HasExited)
                throw new InvalidOperationException("The Lumen engine exited before it became ready.");
            var line = await Task.Run(() => process.StandardOutput.ReadLine(), ct);
            if (line == null) continue;
            var match = Regex.Match(line, @"LUMEN_READY port=(\d+) token=(\S+)");
            if (match.Success)
                return (int.Parse(match.Groups[1].Value), match.Groups[2].Value);
        }
        throw new TimeoutException("The Lumen engine did not become ready.");
    }
}
