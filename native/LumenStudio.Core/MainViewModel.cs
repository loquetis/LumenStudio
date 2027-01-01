using System.Collections.ObjectModel;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;

namespace LumenStudio.Core;

public partial class MainViewModel : ObservableObject
{
    public static readonly string[] Screens =
    [
        "Home", "Image", "Video", "Auto Video", "Music & Audio",
        "Projects", "Library", "Models", "Queue & Logs", "Settings",
    ];

    [ObservableProperty] private string currentScreen = "Home";
    [ObservableProperty] private string statusText = "Starting engine…";
    [ObservableProperty] private string gpuText = "GPU n/a";
    [ObservableProperty] private string jobStrip = "Idle";
    [ObservableProperty] private double jobProgress;
    [ObservableProperty] private string version = "2.0.0";
    [ObservableProperty] private string paletteQuery = "";
    [ObservableProperty] private bool paletteOpen;
    [ObservableProperty] private string imagePrompt = "a red fox in snow, cinematic light";
    [ObservableProperty] private string imageModel = "flux2-klein";
    [ObservableProperty] private string videoPrompt = "a lantern glowing in a pine forest, slow camera push";
    [ObservableProperty] private string videoModel = "wan-2.2-ti2v-5b";
    [ObservableProperty] private string musicDescription = "warm lo-fi beat with soft piano and rain";
    [ObservableProperty] private string musicModel = "ace-step-1.5-turbo";
    [ObservableProperty] private string autoTopic = "";
    [ObservableProperty] private string logFilter = "all";
    [ObservableProperty] private string librarySearch = "";

    public ObservableCollection<string> PaletteMatches { get; } = new();
    public ObservableCollection<JobDto> Jobs { get; } = new();
    public ObservableCollection<AssetDto> Assets { get; } = new();
    public ObservableCollection<ModelDto> Models { get; } = new();
    public ObservableCollection<LogDto> Logs { get; } = new();
    public ObservableCollection<ProjectDto> Projects { get; } = new();

    public EngineClient? Client { get; set; }

    [RelayCommand]
    public void Navigate(string screen)
    {
        if (Screens.Contains(screen))
            CurrentScreen = screen;
        PaletteOpen = false;
    }

    [RelayCommand]
    public void TogglePalette()
    {
        PaletteOpen = !PaletteOpen;
        RefreshPalette();
    }

    public void RefreshPalette()
    {
        PaletteMatches.Clear();
        var query = (PaletteQuery ?? "").Trim();
        foreach (var screen in Screens)
        {
            if (query.Length == 0 || screen.Contains(query, StringComparison.OrdinalIgnoreCase))
                PaletteMatches.Add(screen);
        }
    }

    public bool JumpPalette()
    {
        RefreshPalette();
        if (PaletteMatches.Count == 0) return false;
        Navigate(PaletteMatches[0]);
        return true;
    }

    public void ApplyQueue(QueueDto? queue)
    {
        Jobs.Clear();
        if (queue == null)
        {
            JobStrip = "Idle";
            JobProgress = 0;
            return;
        }
        foreach (var job in queue.Jobs)
            Jobs.Add(job);
        var running = queue.Running;
        if (running == null)
        {
            JobStrip = queue.QueuedCount > 0 ? $"{queue.QueuedCount} queued" : "Idle";
            JobProgress = 0;
            return;
        }
        JobProgress = Math.Clamp(running.Progress, 0, 1);
        JobStrip = $"{running.Title}  {Formatters.Hms(running.ElapsedSeconds)} elapsed  {Formatters.Hms(running.RemainingSeconds)} left";
    }

    public Dictionary<string, object?> ImagePayload() => new()
    {
        ["model"] = ImageModel,
        ["prompt"] = ImagePrompt,
        ["width"] = 768,
        ["height"] = 768,
        ["steps"] = 4,
        ["count"] = 1,
        ["seed"] = -1,
    };

    public Dictionary<string, object?> VideoPayload() => new()
    {
        ["model"] = VideoModel,
        ["prompt"] = VideoPrompt,
        ["frames"] = 49,
        ["width"] = 832,
        ["height"] = 480,
        ["steps"] = 20,
        ["seed"] = -1,
    };

    public Dictionary<string, object?> MusicPayload() => new()
    {
        ["model"] = MusicModel,
        ["description"] = MusicDescription,
        ["length"] = 25,
        ["takes"] = 1,
        ["instrumental"] = true,
    };
}
