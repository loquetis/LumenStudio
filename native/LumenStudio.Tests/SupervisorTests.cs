using System.Diagnostics;
using LumenStudio.Core;

namespace LumenStudio.Tests;

public class SupervisorTests
{
    [Fact]
    public void Hidden_start_info_creates_no_window()
    {
        var info = ProcessSupervisor.HiddenStartInfo(new EngineLaunch
        {
            FileName = "python",
            Arguments = "-m app --headless",
            WorkingDirectory = ".",
        });
        Assert.True(info.CreateNoWindow);
        Assert.False(info.UseShellExecute);
        Assert.True(info.RedirectStandardOutput);
    }

    [Fact]
    public async Task Start_reads_ready_line_and_stop_kills_process()
    {
        var supervisor = new ProcessSupervisor();
        await supervisor.StartAsync(PythonLaunch("import time\nprint('LUMEN_READY port=8765 token=abc123', flush=True)\ntime.sleep(30)\n"));
        Assert.Equal("http://127.0.0.1:8765", supervisor.BaseUrl);
        Assert.Equal("abc123", supervisor.Token);
        supervisor.Stop();
    }

    [Fact]
    public async Task Crash_raises_event_and_restart_increments()
    {
        var supervisor = new ProcessSupervisor();
        var crashed = new TaskCompletionSource();
        supervisor.Crashed += () => crashed.TrySetResult();
        await supervisor.StartAsync(PythonLaunch("print('LUMEN_READY port=8766 token=crash', flush=True)\n"));
        var finished = await Task.WhenAny(crashed.Task, Task.Delay(8000));
        Assert.Same(crashed.Task, finished);
        await supervisor.RestartAsync(PythonLaunch("import time\nprint('LUMEN_READY port=8767 token=again', flush=True)\ntime.sleep(20)\n"));
        Assert.Equal(1, supervisor.RestartCount);
        Assert.Equal("again", supervisor.Token);
        supervisor.Stop();
    }

    private static EngineLaunch PythonLaunch(string code)
    {
        var path = Path.Combine(Path.GetTempPath(), "lumen-engine-" + Guid.NewGuid().ToString("N") + ".py");
        File.WriteAllText(path, code);
        return new EngineLaunch
        {
            FileName = OperatingSystem.IsWindows() ? "python" : "python3",
            Arguments = "\"" + path + "\"",
            WorkingDirectory = Path.GetTempPath(),
        };
    }
}
