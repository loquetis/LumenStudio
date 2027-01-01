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
    [ObservableProperty] private string version = "2.0.1";
    [ObservableProperty] private string paletteQuery = "";
    [ObservableProperty] private bool paletteOpen;

    [ObservableProperty] private string imagePrompt = "a red fox in snow, cinematic light";
    [ObservableProperty] private string imageNegative = "";
    [ObservableProperty] private string imageModel = "flux2-klein";
    [ObservableProperty] private string imageSampler = "euler";
    [ObservableProperty] private string imageScheduler = "simple";
    [ObservableProperty] private string imageLora = "";
    [ObservableProperty] private double imageLoraWeight = 0.8;
    [ObservableProperty] private string imageVae = "";
    [ObservableProperty] private string imageUpscaler = "realesrgan-x4plus";
    [ObservableProperty] private string imageFormat = "png";
    [ObservableProperty] private int imageWidth = 1024;
    [ObservableProperty] private int imageHeight = 1024;
    [ObservableProperty] private int imageSteps = 4;
    [ObservableProperty] private double imageGuidance = 1.0;
    [ObservableProperty] private int imageSeed = -1;
    [ObservableProperty] private bool imageSeedLocked;
    [ObservableProperty] private int imageCount = 1;
    [ObservableProperty] private int imageClipSkip = 1;
    [ObservableProperty] private double imageDenoise = 0.65;
    [ObservableProperty] private bool imageLowVram;

    [ObservableProperty] private string videoPrompt = "a lantern glowing in a pine forest, slow camera push";
    [ObservableProperty] private string videoNegative = "";
    [ObservableProperty] private string videoModel = "wan-2.2-ti2v-5b";
    [ObservableProperty] private string videoMotion = "slow camera push";
    [ObservableProperty] private int videoWidth = 832;
    [ObservableProperty] private int videoHeight = 480;
    [ObservableProperty] private int videoFrames = 49;
    [ObservableProperty] private int videoFps = 16;
    [ObservableProperty] private int videoSteps = 20;
    [ObservableProperty] private double videoCfg = 5;
    [ObservableProperty] private int videoSeed = -1;
    [ObservableProperty] private double videoLength = 2;

    [ObservableProperty] private string musicDescription = "warm lo-fi beat with soft piano and rain";
    [ObservableProperty] private string musicLyrics = "[verse]\nrain on the cabin roof\n[chorus]\nhold the quiet light";
    [ObservableProperty] private string musicModel = "ace-step-1.5-turbo";
    [ObservableProperty] private string musicGenre = "Lo-fi";
    [ObservableProperty] private bool musicInstrumental;
    [ObservableProperty] private double musicLength = 60;
    [ObservableProperty] private int musicTakes = 1;
    [ObservableProperty] private int musicSeed = -1;
    [ObservableProperty] private int musicBpm = 84;
    [ObservableProperty] private string musicKey = "C minor";

    [ObservableProperty] private string voiceEngine = "f5-tts";
    [ObservableProperty] private string voiceRef = "current";
    [ObservableProperty] private string voiceText = "Hello from Lumen Studio.";
    [ObservableProperty] private double voiceSpeed = 1.0;
    [ObservableProperty] private string whisperModel = "small";
    [ObservableProperty] private string whisperLanguage = "en";
    [ObservableProperty] private string whisperPath = "";

    [ObservableProperty] private string autoTopic = "";
    [ObservableProperty] private string autoStyle = "clear and cinematic";
    [ObservableProperty] private int autoLength = 30;
    [ObservableProperty] private string autoAspect = "16:9";
    [ObservableProperty] private bool autoFullyAutomatic;
    [ObservableProperty] private bool autoMusic = true;
    [ObservableProperty] private bool autoCaptions = true;
    [ObservableProperty] private string autoVoice = "f5-tts";
    [ObservableProperty] private string autoVoiceRef = "current";

    [ObservableProperty] private string logFilter = "all";
    [ObservableProperty] private string logLevel = "all";
    [ObservableProperty] private string logSearch = "";
    [ObservableProperty] private bool logAutoScroll = true;
    [ObservableProperty] private string librarySearch = "";
    [ObservableProperty] private string libraryKind = "all";
    [ObservableProperty] private string libraryModel = "all";
    [ObservableProperty] private string librarySort = "newest";
    [ObservableProperty] private bool queuePaused;

    public ObservableCollection<string> PaletteMatches { get; } = new();
    public ObservableCollection<JobDto> Jobs { get; } = new();
    public ObservableCollection<AssetDto> Assets { get; } = new();
    public ObservableCollection<ModelDto> Models { get; } = new();
    public ObservableCollection<LogDto> Logs { get; } = new();
    public ObservableCollection<ProjectDto> Projects { get; } = new();
    public ObservableCollection<SceneDraft> Scenes { get; } = new();
    public ObservableCollection<int> SelectedAssetIds { get; } = new();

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
            QueuePaused = false;
            return;
        }
        QueuePaused = queue.Paused;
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

    public void ApplySizePreset(string preset)
    {
        (ImageWidth, ImageHeight) = preset switch
        {
            "16:9" => (1280, 736),
            "9:16" => (736, 1280),
            _ => (1024, 1024),
        };
    }

    public void RandomizeImageSeed()
    {
        if (!ImageSeedLocked)
            ImageSeed = Random.Shared.Next(0, int.MaxValue);
    }

    public void MoveScene(int index, int delta)
    {
        var target = index + delta;
        if (index < 0 || target < 0 || index >= Scenes.Count || target >= Scenes.Count) return;
        Scenes.Move(index, target);
    }

    public IEnumerable<AssetDto> FilteredAssets()
    {
        IEnumerable<AssetDto> query = Assets;
        if (!string.IsNullOrWhiteSpace(LibraryKind) && LibraryKind != "all")
            query = query.Where(a => string.Equals(a.Kind, LibraryKind, StringComparison.OrdinalIgnoreCase) || string.Equals(Formatters.MediaKind(a), LibraryKind, StringComparison.OrdinalIgnoreCase));
        if (!string.IsNullOrWhiteSpace(LibraryModel) && LibraryModel != "all")
            query = query.Where(a => string.Equals(a.Model, LibraryModel, StringComparison.OrdinalIgnoreCase));
        if (!string.IsNullOrWhiteSpace(LibrarySearch))
        {
            var needle = LibrarySearch.Trim();
            query = query.Where(a =>
                (a.Label ?? "").Contains(needle, StringComparison.OrdinalIgnoreCase) ||
                (a.Prompt ?? "").Contains(needle, StringComparison.OrdinalIgnoreCase) ||
                (a.Model ?? "").Contains(needle, StringComparison.OrdinalIgnoreCase) ||
                a.Path.Contains(needle, StringComparison.OrdinalIgnoreCase));
        }
        return LibrarySort switch
        {
            "oldest" => query.OrderBy(a => a.CreatedAt).ThenBy(a => a.Id),
            "name" => query.OrderBy(a => a.Label ?? a.Path),
            "model" => query.OrderBy(a => a.Model).ThenByDescending(a => a.Id),
            _ => query.OrderByDescending(a => a.CreatedAt).ThenByDescending(a => a.Id),
        };
    }

    public IEnumerable<JobDto> ParentJobs() => Jobs.Where(j => j.ParentId == null);
    public IEnumerable<JobDto> ChildJobs(int parentId) => Jobs.Where(j => j.ParentId == parentId);

    public Dictionary<string, object?> ImagePayload() => new()
    {
        ["model"] = ImageModel,
        ["prompt"] = ImagePrompt,
        ["negative"] = ImageNegative,
        ["width"] = ImageWidth,
        ["height"] = ImageHeight,
        ["steps"] = ImageSteps,
        ["guidance"] = ImageGuidance,
        ["count"] = ImageCount,
        ["seed"] = ImageSeed,
        ["sampler"] = ImageSampler,
        ["scheduler"] = ImageScheduler,
        ["lora"] = string.IsNullOrWhiteSpace(ImageLora) ? "" : $"{ImageLora}, strength {ImageLoraWeight:0.00}",
        ["vae"] = ImageVae,
        ["clip_skip"] = ImageClipSkip,
        ["denoise"] = ImageDenoise,
        ["format"] = ImageFormat,
        ["low_vram"] = ImageLowVram,
    };

    public Dictionary<string, object?> VideoPayload() => new()
    {
        ["model"] = VideoModel,
        ["prompt"] = VideoPrompt,
        ["negative"] = VideoNegative,
        ["motion"] = VideoMotion,
        ["frames"] = VideoFrames,
        ["fps"] = VideoFps,
        ["width"] = VideoWidth,
        ["height"] = VideoHeight,
        ["steps"] = VideoSteps,
        ["cfg"] = VideoCfg,
        ["seed"] = VideoSeed,
        ["length"] = VideoLength,
    };

    public Dictionary<string, object?> MusicPayload() => new()
    {
        ["model"] = MusicModel,
        ["description"] = MusicDescription,
        ["prompt"] = MusicDescription,
        ["lyrics"] = MusicLyrics,
        ["genre"] = MusicGenre,
        ["length"] = MusicLength,
        ["takes"] = MusicTakes,
        ["seed"] = MusicSeed,
        ["bpm"] = MusicBpm,
        ["key"] = MusicKey,
        ["instrumental"] = MusicInstrumental,
    };

    public Dictionary<string, object?> VoicePayload() => new()
    {
        ["engine"] = VoiceEngine,
        ["model"] = VoiceEngine,
        ["text"] = VoiceText,
        ["voice_ref"] = VoiceRef,
        ["speed"] = VoiceSpeed,
    };

    public Dictionary<string, object?> TranscribePayload() => new()
    {
        ["path"] = WhisperPath,
        ["model"] = WhisperModel,
        ["whisper_model"] = WhisperModel,
        ["language"] = WhisperLanguage,
    };

    public Dictionary<string, object?> AutoVideoPayload() => new()
    {
        ["topic"] = AutoTopic,
        ["length_seconds"] = AutoLength,
        ["style"] = AutoStyle,
        ["aspect"] = AutoAspect,
        ["fully_automatic"] = AutoFullyAutomatic,
        ["music"] = AutoMusic,
        ["captions"] = AutoCaptions,
        ["voice_engine"] = AutoVoice,
        ["voice_ref"] = AutoVoiceRef,
    };
}
