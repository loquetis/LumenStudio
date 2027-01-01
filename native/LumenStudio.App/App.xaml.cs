using System.Diagnostics;
using System.IO;
using System.Windows;
using LumenStudio.Core;
using Wpf.Ui.Appearance;
using Wpf.Ui.Controls;

namespace LumenStudio.App;

public partial class App : Application
{
    public static ProcessSupervisor Supervisor { get; } = new();
    public static MainViewModel ViewModel { get; } = new();
    public static bool MockMode { get; private set; }
    public static string? CaptureDir { get; private set; }
    public static string DataDir { get; private set; } = "";

    private async void OnStartup(object sender, StartupEventArgs e)
    {
        MockMode = e.Args.Contains("--mock") || Environment.GetEnvironmentVariable("LUMEN_MOCK") == "1";
        CaptureDir = ArgValue(e.Args, "--capture");
        DataDir = ArgValue(e.Args, "--data-dir")
            ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "LumenStudio");
        Directory.CreateDirectory(DataDir);
        ApplicationThemeManager.Apply(ApplicationTheme.Dark, WindowBackdropType.Mica);

        var window = new MainWindow();
        MainWindow = window;
        window.Show();

        try
        {
            await StartEngineAsync();
            ViewModel.Client = new EngineClient(Supervisor.BaseUrl!, Supervisor.Token!);
            var health = await ViewModel.Client.HealthAsync();
            ViewModel.Version = health?.Version ?? ReadVersion();
            if (string.IsNullOrWhiteSpace(ViewModel.Version)) ViewModel.Version = "2.0.1";
            ViewModel.StatusText = $"Engine {ViewModel.Version} ready";
            Supervisor.Crashed += async () =>
            {
                ViewModel.StatusText = "Engine crashed, restarting…";
                await StartEngineAsync();
                ViewModel.Client = new EngineClient(Supervisor.BaseUrl!, Supervisor.Token!);
                ViewModel.StatusText = "Engine restarted";
            };
            await window.RefreshAllAsync();
            if (!string.IsNullOrWhiteSpace(CaptureDir))
                await window.CaptureScreensAsync(CaptureDir);
        }
        catch (Exception ex)
        {
            ViewModel.StatusText = "Engine failed: " + ex.Message;
            if (!string.IsNullOrWhiteSpace(CaptureDir))
            {
                Console.Error.WriteLine(ex);
                Shutdown(1);
                return;
            }
            System.Windows.MessageBox.Show(ex.Message, "Lumen Studio", System.Windows.MessageBoxButton.OK, System.Windows.MessageBoxImage.Error);
        }
    }

    protected override void OnExit(ExitEventArgs e)
    {
        Supervisor.Stop();
        base.OnExit(e);
    }

    private async Task StartEngineAsync()
    {
        var launch = BuildLaunch();
        await Supervisor.StartAsync(launch);
    }

    private EngineLaunch BuildLaunch()
    {
        var root = AppContext.BaseDirectory;
        var engineExe = Path.Combine(root, "engine", "LumenEngine.exe");
        var repoEngine = Environment.GetEnvironmentVariable("LUMEN_ENGINE");
        string file;
        string args;
        string work;
        if (!string.IsNullOrWhiteSpace(repoEngine) && File.Exists(repoEngine))
        {
            file = repoEngine;
            args = "";
            work = Path.GetDirectoryName(repoEngine) ?? root;
        }
        else if (File.Exists(engineExe))
        {
            file = engineExe;
            args = "";
            work = Path.GetDirectoryName(engineExe) ?? root;
        }
        else
        {
            file = FindPython();
            args = "-m app";
            work = FindRepoRoot();
        }
        var extra = $" --headless --data-dir \"{DataDir}\"";
        if (MockMode) extra += " --mock";
        return new EngineLaunch
        {
            FileName = file,
            Arguments = (args + extra).Trim(),
            WorkingDirectory = work,
            Mock = MockMode,
        };
    }

    private static string FindPython()
    {
        var repo = FindRepoRoot();
        var venv = Path.Combine(repo, ".venv", "Scripts", "python.exe");
        if (File.Exists(venv)) return venv;
        return "python";
    }

    private static string FindRepoRoot()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir != null)
        {
            if (File.Exists(Path.Combine(dir.FullName, "app", "main.py")))
                return dir.FullName;
            dir = dir.Parent;
        }
        return Directory.GetCurrentDirectory();
    }

    private static string ReadVersion()
    {
        var path = Path.Combine(AppContext.BaseDirectory, "VERSION");
        return File.Exists(path) ? File.ReadAllText(path).Trim() : "2.0.1";
    }

    private static string? ArgValue(string[] args, string name)
    {
        for (var i = 0; i < args.Length - 1; i++)
            if (args[i] == name) return args[i + 1];
        return null;
    }
}
