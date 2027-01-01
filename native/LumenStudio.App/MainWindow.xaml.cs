using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using LumenStudio.Core;
using Microsoft.Win32;
using Wpf.Ui.Appearance;
using Wpf.Ui.Controls;

namespace LumenStudio.App;

public partial class MainWindow : FluentWindow
{
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(1.2) };
    private readonly TrayNotifier _tray = new();
    private readonly List<AssetDto> _assets = new();
    private readonly HashSet<int> _selectedAssets = new();
    private readonly HashSet<int> _expandedJobs = new();
    private int? _autoJob;
    private int? _selectedModel;
    private readonly Dictionary<string, System.Windows.Controls.TextBox> _settingsBoxes = new();
    private readonly HashSet<int> _notifiedJobs = new();
    private bool _toastPrimed;
    private bool _exportingLogs;

    public MainWindow()
    {
        InitializeComponent();
        ApplicationThemeManager.Apply(this);
        WindowPlacement.Restore(this);
        _timer.Tick += async (_, _) => await RefreshLiveAsync();
        Loaded += (_, _) =>
        {
            PaintNavButtons(this);
            ShowScreen("Home");
            _timer.Start();
        };
        Closing += (_, _) =>
        {
            WindowPlacement.Save(this);
            _tray.Dispose();
        };
    }

    public async Task RefreshAllAsync()
    {
        VersionLabel.Text = App.ViewModel.Version;
        EngineStatus.Text = "ready";
        Title = $"Lumen Studio {App.ViewModel.Version}";
        await RefreshLiveAsync();
        await ReloadScreenAsync();
    }

    private EngineClient? Client => App.ViewModel.Client;
    private MainViewModel Vm => App.ViewModel;

    private async void NavClick(object sender, RoutedEventArgs e)
    {
        if (sender is FrameworkElement element && element.Tag is string screen)
        {
            ShowScreen(screen);
            await ReloadScreenAsync();
        }
    }

    public void ShowScreen(string screen)
    {
        Vm.Navigate(screen);
        ScreenHost.Content = BuildScreen(screen);
    }

    private async Task ReloadScreenAsync()
    {
        if (Client == null) return;
        try
        {
            var screen = Vm.CurrentScreen;
            if (screen is "Home" or "Library" or "Projects" or "Queue & Logs" or "Image" or "Music & Audio")
                await LoadAssetsAsync();
            if (screen is "Models" or "Image")
                await LoadModelsAsync();
            if (screen == "Projects")
                await LoadProjectsAsync();
            if (screen == "Queue & Logs")
                await LoadLogsAsync();
            if (screen == "Auto Video")
                await SyncAutoVideoAsync();
            ScreenHost.Content = BuildScreen(screen);
        }
        catch (Exception ex)
        {
            Vm.StatusText = ex.Message;
        }
    }

    private async Task LoadAssetsAsync()
    {
        if (Client == null) return;
        var library = await Client.LibraryAsync();
        _assets.Clear();
        Vm.Assets.Clear();
        if (!library.TryGetProperty("assets", out var assets)) return;
        foreach (var item in assets.EnumerateArray())
        {
            var asset = ReadAsset(item);
            _assets.Add(asset);
            Vm.Assets.Add(asset);
        }
    }

    private async Task LoadModelsAsync()
    {
        if (Client == null) return;
        var models = await Client.ModelsAsync();
        Vm.Models.Clear();
        if (!models.TryGetProperty("models", out var list)) return;
        foreach (var item in list.EnumerateArray())
            Vm.Models.Add(ReadModel(item));
    }

    private async Task LoadProjectsAsync()
    {
        if (Client == null) return;
        var projects = await Client.ProjectsAsync();
        Vm.Projects.Clear();
        if (!projects.TryGetProperty("projects", out var list)) return;
        foreach (var item in list.EnumerateArray())
        {
            Vm.Projects.Add(new ProjectDto
            {
                Id = item.GetProperty("id").GetInt32(),
                Name = item.GetProperty("name").GetString() ?? "",
                Kind = item.TryGetProperty("kind", out var kind) ? kind.GetString() : "",
                AssetCount = item.TryGetProperty("asset_count", out var count) ? count.GetInt32() : 0,
            });
        }
    }

    private async Task RefreshLiveAsync()
    {
        if (Client == null) return;
        try
        {
            var gpu = await Client.GpuAsync();
            GpuLabel.Text = Formatters.GpuLabel(gpu);
            var queue = await Client.JobsAsync();
            Vm.ApplyQueue(queue);
            JobStrip.Text = Vm.JobStrip;
            JobBar.Value = Vm.JobProgress;
            TaskbarItemInfo ??= new System.Windows.Shell.TaskbarItemInfo();
            TaskbarItemInfo.ProgressState = queue?.Running != null ? System.Windows.Shell.TaskbarItemProgressState.Normal : System.Windows.Shell.TaskbarItemProgressState.None;
            if (queue?.Running != null)
                TaskbarItemInfo.ProgressValue = Math.Clamp(Math.Max(queue.Running.Progress, 0.02), 0.02, 1);
            MaybeNotify(queue);
            if (Vm.CurrentScreen == "Queue & Logs")
            {
                await LoadLogsAsync();
                ScreenHost.Content = QueueScreen();
            }
            if (Vm.CurrentScreen == "Auto Video" && _autoJob != null)
            {
                await SyncAutoVideoAsync();
                ScreenHost.Content = AutoVideoScreen();
            }
        }
        catch
        {
            GpuLabel.Text = "Engine offline";
        }
    }

    private void MaybeNotify(QueueDto? queue)
    {
        var doneJobs = queue?.Jobs.Where(j => j.Status == "done" && j.ParentId == null).ToList() ?? [];
        if (!_toastPrimed)
        {
            foreach (var job in doneJobs) _notifiedJobs.Add(job.Id);
            _toastPrimed = true;
            return;
        }
        var done = doneJobs.LastOrDefault(j => !_notifiedJobs.Contains(j.Id));
        if (done == null) return;
        _notifiedJobs.Add(done.Id);
        try
        {
            _tray.Show("Lumen Studio", done.Title + " finished");
            ToastStatus.Text = "Notified: " + done.Title;
        }
        catch { /* Balloon tips can be disabled by policy. */ }
    }

    private UIElement BuildScreen(string screen) => screen switch
    {
        "Image" => ImageScreen(),
        "Video" => VideoScreen(),
        "Auto Video" => AutoVideoScreen(),
        "Music & Audio" => MusicScreen(),
        "Projects" => ProjectsScreen(),
        "Library" => LibraryScreen(),
        "Models" => ModelsScreen(),
        "Queue & Logs" => QueueScreen(),
        "Settings" => SettingsScreen(),
        _ => HomeScreen(),
    };

    private UIElement HomeScreen()
    {
        var panel = new StackPanel();
        var hero = SurfaceCard();
        hero.Margin = new Thickness(0, 0, 0, 16);
        hero.Padding = new Thickness(20);
        hero.Content = new StackPanel
        {
            Children =
            {
                Heading("Home", "Local image, video, music and voice on this PC."),
                Muted("One GPU job at a time. Estimates come from this machine's recent runs."),
            },
        };
        panel.Children.Add(hero);
        var actions = new WrapPanel();
        actions.Children.Add(QuickCard("Image", "About 20 s", "NavImage", "Image"));
        actions.Children.Add(QuickCard("Video", "About 6 min", "QuickVideo", "Video"));
        actions.Children.Add(QuickCard("Auto Video", "Script, then scenes", "QuickAuto", "Auto Video"));
        actions.Children.Add(QuickCard("Music", "About 30 s", "QuickMusic", "Music & Audio"));
        panel.Children.Add(actions);
        panel.Children.Add(Label("Recent outputs"));
        var grid = new WrapPanel();
        foreach (var asset in Vm.FilteredAssets().Take(12))
            grid.Children.Add(AssetCard(asset));
        panel.Children.Add(grid);
        if (_assets.Count == 0)
            panel.Children.Add(Muted("No outputs yet. Generate an image or run Auto Video."));
        return panel;
    }

    private Card QuickCard(string title, string eta, string automationId, string screen)
    {
        var button = PaintButton(new Wpf.Ui.Controls.Button { Content = "Open", Appearance = ControlAppearance.Primary, Margin = new Thickness(0, 8, 0, 0) });
        button.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, automationId);
        button.Click += async (_, _) => { ShowScreen(screen); await ReloadScreenAsync(); };
        var stack = new StackPanel();
        stack.Children.Add(new System.Windows.Controls.TextBlock { Text = title, FontSize = 18, FontWeight = FontWeights.SemiBold, Foreground = TextBrush });
        stack.Children.Add(Muted(eta));
        stack.Children.Add(button);
        var card = SurfaceCard();
        card.Width = 220;
        card.Margin = new Thickness(0, 0, 12, 12);
        card.Padding = new Thickness(14);
        card.Content = stack;
        return card;
    }

    private UIElement ImageScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Image", "Generate, edit or upscale. Basic controls stay visible; the rest is under Advanced."));
        panel.Children.Add(Label("Model"));
        panel.Children.Add(Combo("ImageModel", ["flux2-klein", "z-image-turbo", "juggernaut-xi", "pony-realism", "flux1-dev-gguf"], Vm.ImageModel, v => Vm.ImageModel = v));
        panel.Children.Add(Label("Prompt"));
        var prompt = Area("ImagePrompt", Vm.ImagePrompt);
        panel.Children.Add(prompt);
        var help = ActionButton("AI help", async () =>
        {
            var result = await Client!.PostAsync("/api/assistant", new { task = "prompt", text = prompt.Text });
            if (result.TryGetProperty("text", out var text)) prompt.Text = text.GetString() ?? prompt.Text;
        });
        panel.Children.Add(help);
        panel.Children.Add(Label("Negative prompt"));
        var negative = Field(Vm.ImageNegative);
        panel.Children.Add(negative);
        var presets = new StackPanel { Orientation = Orientation.Horizontal };
        foreach (var preset in new[] { "1:1", "16:9", "9:16" })
        {
            var chip = PaintButton(new Wpf.Ui.Controls.Button { Content = preset, Margin = new Thickness(0, 0, 8, 8) });
            chip.Click += (_, _) => { Vm.ApplySizePreset(preset); ScreenHost.Content = ImageScreen(); };
            presets.Children.Add(chip);
        }
        panel.Children.Add(presets);
        var seed = Field(Vm.ImageSeed.ToString());
        var count = Field(Vm.ImageCount.ToString());
        var steps = Field(Vm.ImageSteps.ToString());
        var cfg = Field(Vm.ImageGuidance.ToString("0.0"));
        var lockSeed = new Wpf.Ui.Controls.ToggleSwitch { Content = "Lock seed", IsChecked = Vm.ImageSeedLocked };
        var random = ActionButton("Random seed", () => { Vm.RandomizeImageSeed(); seed.Text = Vm.ImageSeed.ToString(); return Task.CompletedTask; });
        panel.Children.Add(Row(Labeled("Seed", seed), Labeled("Batch", count), Labeled("Steps", steps), Labeled("CFG", cfg)));
        panel.Children.Add(Row(lockSeed, random));

        var advanced = new Expander { Header = "Advanced", Margin = new Thickness(0, 8, 0, 8) };
        var adv = new StackPanel();
        adv.Children.Add(Label("Sampler"));
        adv.Children.Add(Combo("ImageSampler", ["euler", "dpmpp_2m", "uni_pc"], Vm.ImageSampler, v => Vm.ImageSampler = v));
        adv.Children.Add(Label("Scheduler"));
        adv.Children.Add(Combo("ImageScheduler", ["simple", "karras", "normal"], Vm.ImageScheduler, v => Vm.ImageScheduler = v));
        var loras = Vm.Models.Where(m => m.Type.Contains("lora", StringComparison.OrdinalIgnoreCase)).Select(m => m.Name).Prepend("").ToArray();
        adv.Children.Add(Label("LoRA"));
        adv.Children.Add(Combo("ImageLora", loras.Length == 1 ? ["", "cinematic-light"] : loras, Vm.ImageLora, v => Vm.ImageLora = v));
        var weight = new Slider { Minimum = 0, Maximum = 1.5, Value = Vm.ImageLoraWeight, Width = 240, Margin = new Thickness(0, 0, 0, 8) };
        weight.ValueChanged += (_, _) => Vm.ImageLoraWeight = weight.Value;
        adv.Children.Add(Label("LoRA weight"));
        adv.Children.Add(weight);
        var vae = Field(Vm.ImageVae);
        var clip = Field(Vm.ImageClipSkip.ToString());
        var denoise = Field(Vm.ImageDenoise.ToString("0.00"));
        adv.Children.Add(Row(Labeled("VAE", vae), Labeled("Clip skip", clip), Labeled("Denoise", denoise)));
        adv.Children.Add(Label("Output format"));
        adv.Children.Add(Combo("ImageFormat", ["png", "jpg", "webp"], Vm.ImageFormat, v => Vm.ImageFormat = v));
        adv.Children.Add(Label("Upscaler"));
        adv.Children.Add(Combo("ImageUpscaler", ["realesrgan-x4plus", "realesrgan-x2plus"], Vm.ImageUpscaler, v => Vm.ImageUpscaler = v));
        var low = new Wpf.Ui.Controls.ToggleSwitch { Content = "Low-VRAM mode", IsChecked = Vm.ImageLowVram };
        adv.Children.Add(low);
        advanced.Content = adv;
        panel.Children.Add(advanced);

        var generate = PaintButton(new Wpf.Ui.Controls.Button { Content = "Generate", Appearance = ControlAppearance.Primary });
        generate.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "GenerateImage");
        generate.Click += async (_, _) =>
        {
            Vm.ImagePrompt = prompt.Text;
            Vm.ImageNegative = negative.Text;
            Vm.ImageSeed = ParseInt(seed.Text, -1);
            Vm.ImageSeedLocked = lockSeed.IsChecked == true;
            Vm.ImageCount = ParseInt(count.Text, 1);
            Vm.ImageSteps = ParseInt(steps.Text, 4);
            Vm.ImageGuidance = ParseDouble(cfg.Text, 1);
            Vm.ImageVae = vae.Text;
            Vm.ImageClipSkip = ParseInt(clip.Text, 1);
            Vm.ImageDenoise = ParseDouble(denoise.Text, 0.65);
            Vm.ImageLowVram = low.IsChecked == true;
            await Client!.PostAsync("/api/generate/image", Vm.ImagePayload());
            JobStrip.Text = "Image queued";
        };
        var upscale = ActionButton("Upscale last", async () =>
        {
            var last = _assets.FirstOrDefault(a => Formatters.MediaKind(a) == "image");
            if (last == null) return;
            await Client!.PostAsync("/api/generate/upscale", new { path = last.Path, scale = 2, model = Vm.ImageUpscaler });
        });
        panel.Children.Add(Row(generate, upscale));
        return panel;
    }

    private UIElement VideoScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Video", "Model, resolution, frames, fps and motion."));
        panel.Children.Add(Label("Model"));
        panel.Children.Add(Combo("VideoModel", ["wan-2.2-ti2v-5b", "ltx-video-2b", "framepack", "ltx-2.5"], Vm.VideoModel, v => Vm.VideoModel = v));
        var prompt = Area("VideoPrompt", Vm.VideoPrompt);
        var negative = Field(Vm.VideoNegative);
        var motion = Field(Vm.VideoMotion);
        var frames = Field(Vm.VideoFrames.ToString());
        var fps = Field(Vm.VideoFps.ToString());
        var width = Field(Vm.VideoWidth.ToString());
        var height = Field(Vm.VideoHeight.ToString());
        var seed = Field(Vm.VideoSeed.ToString());
        panel.Children.Add(Label("Prompt")); panel.Children.Add(prompt);
        panel.Children.Add(Label("Negative prompt")); panel.Children.Add(negative);
        panel.Children.Add(Label("Motion")); panel.Children.Add(motion);
        panel.Children.Add(Row(Labeled("Frames", frames), Labeled("FPS", fps), Labeled("Width", width), Labeled("Height", height), Labeled("Seed", seed)));
        var advanced = new Expander { Header = "Advanced" };
        var steps = Field(Vm.VideoSteps.ToString());
        var cfg = Field(Vm.VideoCfg.ToString("0.0"));
        var length = Field(Vm.VideoLength.ToString("0.0"));
        advanced.Content = Row(Labeled("Steps", steps), Labeled("CFG", cfg), Labeled("Length seconds", length));
        panel.Children.Add(advanced);
        var timeline = SurfaceCard();
        timeline.Margin = new Thickness(0, 8, 0, 8);
        timeline.Padding = new Thickness(12);
        timeline.Content = Muted("Timeline  ·  V1 picture   A1 narration   A2 music bed   T1 captions");
        panel.Children.Add(timeline);
        var generate = PaintButton(new Wpf.Ui.Controls.Button { Content = "Generate clip", Appearance = ControlAppearance.Primary });
        generate.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "GenerateVideo");
        generate.Click += async (_, _) =>
        {
            Vm.VideoPrompt = prompt.Text;
            Vm.VideoNegative = negative.Text;
            Vm.VideoMotion = motion.Text;
            Vm.VideoFrames = ParseInt(frames.Text, 49);
            Vm.VideoFps = ParseInt(fps.Text, 16);
            Vm.VideoWidth = ParseInt(width.Text, 832);
            Vm.VideoHeight = ParseInt(height.Text, 480);
            Vm.VideoSeed = ParseInt(seed.Text, -1);
            Vm.VideoSteps = ParseInt(steps.Text, 20);
            Vm.VideoCfg = ParseDouble(cfg.Text, 5);
            Vm.VideoLength = ParseDouble(length.Text, 2);
            await Client!.PostAsync("/api/generate/video", Vm.VideoPayload());
        };
        panel.Children.Add(generate);
        return panel;
    }

    private UIElement AutoVideoScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Auto Video", "Write a script, review every scene, then render the MP4."));
        var topic = Field(Vm.AutoTopic);
        topic.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "AutoTopic");
        var length = Field(Vm.AutoLength.ToString());
        var style = Field(Vm.AutoStyle);
        panel.Children.Add(Label("Topic or subject")); panel.Children.Add(topic);
        panel.Children.Add(Row(Labeled("Length seconds", length), Labeled("Style", style)));
        panel.Children.Add(Label("Aspect"));
        panel.Children.Add(Combo("AutoAspect", ["16:9", "9:16", "1:1"], Vm.AutoAspect, v => Vm.AutoAspect = v));
        panel.Children.Add(Label("Voice engine"));
        panel.Children.Add(Combo("AutoVoice", ["f5-tts", "voxcpm2", "qwen3-tts"], Vm.AutoVoice, v => Vm.AutoVoice = v));
        panel.Children.Add(Label("Reference voice"));
        panel.Children.Add(Combo("AutoRef", ["current", "previous"], Vm.AutoVoiceRef, v => Vm.AutoVoiceRef = v));
        var music = new Wpf.Ui.Controls.ToggleSwitch { Content = "Music", IsChecked = Vm.AutoMusic };
        var captions = new Wpf.Ui.Controls.ToggleSwitch { Content = "Captions", IsChecked = Vm.AutoCaptions };
        var auto = new Wpf.Ui.Controls.ToggleSwitch { Content = "Fully automatic (skip review)", IsChecked = Vm.AutoFullyAutomatic };
        auto.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "AutoFullyAutomatic");
        panel.Children.Add(music); panel.Children.Add(captions); panel.Children.Add(auto);
        var create = PaintButton(new Wpf.Ui.Controls.Button { Content = "Create video", Appearance = ControlAppearance.Primary });
        create.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "CreateAutoVideo");
        create.Click += async (_, _) =>
        {
            Vm.AutoTopic = topic.Text;
            Vm.AutoLength = ParseInt(length.Text, 30);
            Vm.AutoStyle = style.Text;
            Vm.AutoMusic = music.IsChecked == true;
            Vm.AutoCaptions = captions.IsChecked == true;
            Vm.AutoFullyAutomatic = auto.IsChecked == true;
            var job = await Client!.PostAsync("/api/autovideo/start", Vm.AutoVideoPayload());
            _autoJob = job.GetProperty("id").GetInt32();
            await SyncAutoVideoAsync();
            ScreenHost.Content = AutoVideoScreen();
        };
        var approve = ActionButton("Approve script", async () =>
        {
            if (_autoJob == null) return;
            var sections = Vm.Scenes.Select(scene => new Dictionary<string, object?>
            {
                ["id"] = scene.Id,
                ["heading"] = scene.Heading,
                ["text"] = scene.Text,
                ["visual_prompt"] = scene.VisualPrompt,
                ["duration"] = scene.Duration,
                ["on_screen_text"] = scene.OnScreenText,
            }).ToList();
            await Client!.PostAsync($"/api/autovideo/{_autoJob}/approve", new { plan = new { sections } });
        });
        panel.Children.Add(Row(create, approve));
        if (Vm.Scenes.Count == 0)
            panel.Children.Add(Muted("The editable scene list appears here as soon as the script is generated."));
        for (var i = 0; i < Vm.Scenes.Count; i++)
            panel.Children.Add(SceneCard(i));
        return panel;
    }

    private Card SceneCard(int index)
    {
        var scene = Vm.Scenes[index];
        var stack = new StackPanel();
        stack.Children.Add(new System.Windows.Controls.TextBlock { Text = $"{scene.Id}  {scene.Heading}", FontWeight = FontWeights.SemiBold, Foreground = TextBrush });
        var text = Area("SceneText" + index, scene.Text);
        text.TextChanged += (_, _) => scene.Text = text.Text;
        var visual = Area("SceneVisual" + index, scene.VisualPrompt);
        visual.TextChanged += (_, _) => scene.VisualPrompt = visual.Text;
        var duration = Field(scene.Duration.ToString("0.0"));
        duration.TextChanged += (_, _) => scene.Duration = ParseDouble(duration.Text, scene.Duration);
        var onscreen = Field(scene.OnScreenText);
        onscreen.TextChanged += (_, _) => scene.OnScreenText = onscreen.Text;
        stack.Children.Add(Label("Narration")); stack.Children.Add(text);
        stack.Children.Add(Label("Visual prompt")); stack.Children.Add(visual);
        stack.Children.Add(Row(Labeled("Seconds", duration), Labeled("On-screen text", onscreen)));
        var up = ActionButton("Up", () => { Vm.MoveScene(index, -1); ScreenHost.Content = AutoVideoScreen(); return Task.CompletedTask; });
        var down = ActionButton("Down", () => { Vm.MoveScene(index, 1); ScreenHost.Content = AutoVideoScreen(); return Task.CompletedTask; });
        var regen = ActionButton("Regenerate scene", async () =>
        {
            var result = await Client!.PostAsync("/api/assistant", new { task = "prompt", text = scene.VisualPrompt });
            if (result.TryGetProperty("text", out var rewritten))
                scene.VisualPrompt = rewritten.GetString() ?? scene.VisualPrompt;
            ScreenHost.Content = AutoVideoScreen();
        });
        stack.Children.Add(Row(up, down, regen));
        var card = SurfaceCard();
        card.Margin = new Thickness(0, 0, 0, 10);
        card.Padding = new Thickness(12);
        card.Content = stack;
        return card;
    }

    private UIElement MusicScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Music & Audio", "Songs, voice, and transcription."));
        panel.Children.Add(Label("Model"));
        panel.Children.Add(Combo("MusicModel", ["ace-step-1.5-turbo", "stable-audio-open"], Vm.MusicModel, v => Vm.MusicModel = v));
        var desc = Field(Vm.MusicDescription);
        var length = Field(Vm.MusicLength.ToString("0"));
        var takes = Field(Vm.MusicTakes.ToString());
        panel.Children.Add(Label("Genre"));
        panel.Children.Add(Combo("MusicGenre", ["Lo-fi", "Ambient", "Cinematic", "Synthwave", "Jazz", "Custom"], Vm.MusicGenre, v => Vm.MusicGenre = v));
        panel.Children.Add(Label("Description")); panel.Children.Add(desc);
        panel.Children.Add(Row(Labeled("Duration", length), Labeled("Takes", takes)));
        var instrumental = new Wpf.Ui.Controls.ToggleSwitch { Content = "Instrumental", IsChecked = Vm.MusicInstrumental };
        panel.Children.Add(instrumental);
        var lyrics = Area("MusicLyrics", Vm.MusicLyrics);
        panel.Children.Add(Label("Lyrics")); panel.Children.Add(lyrics);
        var write = ActionButton("Write lyrics", async () =>
        {
            var result = await Client!.PostAsync("/api/assistant", new { task = "lyrics", text = desc.Text });
            if (result.TryGetProperty("text", out var text)) lyrics.Text = text.GetString() ?? lyrics.Text;
        });
        panel.Children.Add(write);
        var advanced = new Expander { Header = "Advanced" };
        var seed = Field(Vm.MusicSeed.ToString());
        var bpm = Field(Vm.MusicBpm.ToString());
        var key = Field(Vm.MusicKey);
        advanced.Content = Row(Labeled("Seed", seed), Labeled("BPM", bpm), Labeled("Key", key));
        panel.Children.Add(advanced);
        var make = PaintButton(new Wpf.Ui.Controls.Button { Content = "Make music", Appearance = ControlAppearance.Primary });
        make.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "MakeMusic");
        make.Click += async (_, _) =>
        {
            Vm.MusicDescription = desc.Text;
            Vm.MusicLyrics = lyrics.Text;
            Vm.MusicLength = ParseDouble(length.Text, 60);
            Vm.MusicTakes = ParseInt(takes.Text, 1);
            Vm.MusicInstrumental = instrumental.IsChecked == true;
            Vm.MusicSeed = ParseInt(seed.Text, -1);
            Vm.MusicBpm = ParseInt(bpm.Text, 84);
            Vm.MusicKey = key.Text;
            await Client!.PostAsync("/api/generate/music", Vm.MusicPayload());
        };
        panel.Children.Add(make);

        panel.Children.Add(Heading("Voice", "Engine, reference clip and speed."));
        panel.Children.Add(Combo("VoiceEngine", ["f5-tts", "voxcpm2", "qwen3-tts"], Vm.VoiceEngine, v => Vm.VoiceEngine = v));
        panel.Children.Add(Combo("VoiceRef", ["current", "previous"], Vm.VoiceRef, v => Vm.VoiceRef = v));
        var voiceText = Area("VoiceText", Vm.VoiceText);
        var speed = new Slider { Minimum = 0.5, Maximum = 1.5, Value = Vm.VoiceSpeed, Width = 240 };
        speed.ValueChanged += (_, _) => Vm.VoiceSpeed = speed.Value;
        panel.Children.Add(voiceText);
        panel.Children.Add(Label("Speed")); panel.Children.Add(speed);
        panel.Children.Add(ActionButton("Generate voice-over", async () =>
        {
            Vm.VoiceText = voiceText.Text;
            await Client!.PostAsync("/api/generate/voice", Vm.VoicePayload());
        }));

        panel.Children.Add(Heading("Transcribe", "Whisper model and language."));
        panel.Children.Add(Combo("WhisperModel", ["tiny", "base", "small", "medium"], Vm.WhisperModel, v => Vm.WhisperModel = v));
        panel.Children.Add(Combo("WhisperLanguage", ["en", "fr", "de", "es", "auto"], Vm.WhisperLanguage, v => Vm.WhisperLanguage = v == "auto" ? "" : v));
        var audioPath = Field(Vm.WhisperPath);
        var browse = ActionButton("Choose audio", () =>
        {
            var picked = PickFile("Audio|*.wav;*.mp3;*.flac;*.ogg;*.m4a");
            if (picked != null) { Vm.WhisperPath = picked; audioPath.Text = picked; }
            return Task.CompletedTask;
        });
        var transcribeButton = ActionButton("Transcribe", async () =>
        {
            Vm.WhisperPath = audioPath.Text;
            if (!File.Exists(Vm.WhisperPath)) return;
            await Client!.PostAsync("/api/generate/transcribe", Vm.TranscribePayload());
        });
        transcribeButton.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "TranscribeButton");
        transcribeButton.IsEnabled = File.Exists(Vm.WhisperPath);
        audioPath.TextChanged += (_, _) => transcribeButton.IsEnabled = File.Exists(audioPath.Text);
        var fromLibrary = ActionButton("Pick from Library", () =>
        {
            var audio = _assets.FirstOrDefault(a => Formatters.MediaKind(a) == "audio");
            if (audio != null) { Vm.WhisperPath = audio.Path; audioPath.Text = audio.Path; }
            transcribeButton.IsEnabled = File.Exists(Vm.WhisperPath);
            return Task.CompletedTask;
        });
        panel.Children.Add(Row(audioPath, browse, fromLibrary));
        panel.Children.Add(transcribeButton);
        return panel;
    }

    private UIElement ProjectsScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Projects", "Named groups of outputs."));
        var name = Field("New project");
        panel.Children.Add(name);
        panel.Children.Add(ActionButton("Create project", async () =>
        {
            await Client!.PostAsync("/api/projects", new { name = name.Text, kind = "mixed" });
            await ReloadScreenAsync();
        }, primary: true));
        foreach (var project in Vm.Projects)
        {
            var projectCard = SurfaceCard();
            projectCard.Margin = new Thickness(0, 0, 0, 8);
            projectCard.Padding = new Thickness(12);
            projectCard.Content = new System.Windows.Controls.TextBlock { Text = $"{project.Name}   {project.Kind}   {project.AssetCount} assets", Foreground = TextBrush };
            panel.Children.Add(projectCard);
        }
        return panel;
    }

    private UIElement LibraryScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Library", "Filter, sort, select, export, or double-click a card to open it."));
        var search = Field(Vm.LibrarySearch);
        var kind = Combo("LibraryKind", ["all", "image", "video", "audio", "music", "text"], Vm.LibraryKind, v => Vm.LibraryKind = v);
        var models = new[] { "all" }.Concat(_assets.Select(a => a.Model ?? "").Where(m => m.Length > 0).Distinct()).ToArray();
        var model = Combo("LibraryModel", models, Vm.LibraryModel, v => Vm.LibraryModel = v);
        var sort = Combo("LibrarySort", ["newest", "oldest", "name", "model"], Vm.LibrarySort, v => Vm.LibrarySort = v);
        var apply = ActionButton("Apply filters", () => { Vm.LibrarySearch = search.Text; ScreenHost.Content = LibraryScreen(); return Task.CompletedTask; });
        panel.Children.Add(Row(search, kind, model, sort, apply));
        var delete = ActionButton("Delete selected", async () =>
        {
            if (_selectedAssets.Count == 0) return;
            if (System.Windows.MessageBox.Show($"Delete {_selectedAssets.Count} outputs?", "Lumen Studio", System.Windows.MessageBoxButton.YesNo) != System.Windows.MessageBoxResult.Yes) return;
            foreach (var id in _selectedAssets.ToList())
                await Client!.PostAsync("/api/assets/delete", new { id });
            _selectedAssets.Clear();
            await ReloadScreenAsync();
        });
        var export = ActionButton("Export selected", () =>
        {
            var folder = PickFolder();
            if (folder == null) return Task.CompletedTask;
            foreach (var asset in _assets.Where(a => _selectedAssets.Contains(a.Id)))
            {
                var dest = Path.Combine(folder, Path.GetFileName(asset.Path));
                if (File.Exists(asset.Path)) File.Copy(asset.Path, dest, overwrite: true);
            }
            return Task.CompletedTask;
        });
        panel.Children.Add(Row(delete, export));
        var wrap = new WrapPanel();
        foreach (var asset in Vm.FilteredAssets())
            wrap.Children.Add(AssetCard(asset, selectable: true));
        panel.Children.Add(wrap);
        return panel;
    }

    private UIElement ModelsScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Models", "Scan any drive, unlink or delete, move, and sync YAML."));
        panel.Children.Add(Row(
            ActionButton("Add folder", async () =>
            {
                var path = PickFolder();
                if (path == null) return;
                await Client!.PostAsync("/api/models/storage", new { path });
                await Client.PostAsync("/api/models/scan", new { });
                await ReloadScreenAsync();
            }, primary: true),
            ActionButton("Scan folders", async () => { await Client!.PostAsync("/api/models/scan", new { }); await ReloadScreenAsync(); }),
            ActionButton("Sync YAML", async () => { await Client!.PostAsync("/api/models/yaml-sync", new { }); })));
        foreach (var model in Vm.Models)
        {
            var row = new Border
            {
                Background = new SolidColorBrush(Color.FromRgb(30, 38, 51)),
                CornerRadius = new CornerRadius(8),
                Padding = new Thickness(10, 8, 10, 8),
                Margin = new Thickness(0, 0, 0, 6),
                Cursor = Cursors.Hand,
                Child = new System.Windows.Controls.TextBlock
                {
                    Text = $"{model.Name}    {model.Type}    {model.SizeGb:0.00} GB    {model.Drive}    {model.Status}",
                    Foreground = new SolidColorBrush(Color.FromRgb(232, 238, 247)),
                },
            };
            row.MouseLeftButtonUp += (_, _) => { _selectedModel = model.Id; ScreenHost.Content = ModelsScreen(); };
            panel.Children.Add(row);
        }
        var selected = Vm.Models.FirstOrDefault(m => m.Id == _selectedModel);
        if (selected != null)
        {
            panel.Children.Add(Muted(selected.Path));
            panel.Children.Add(Row(
                ActionButton("Unlink", async () => { await Client!.PostAsync($"/api/models/{selected.Id}/unlink", new { }); await ReloadScreenAsync(); }),
                ActionButton("Delete file…", async () =>
                {
                    if (System.Windows.MessageBox.Show($"Delete {selected.Name} to the Recycle Bin?", "Lumen Studio", System.Windows.MessageBoxButton.YesNo) != System.Windows.MessageBoxResult.Yes) return;
                    await Client!.PostAsync($"/api/models/{selected.Id}/delete", new { confirm = true });
                    await ReloadScreenAsync();
                }),
                ActionButton("Move to…", async () =>
                {
                    var target = PickFolder();
                    if (target == null) return;
                    await Client!.PostAsync($"/api/models/{selected.Id}/move", new { target });
                    await ReloadScreenAsync();
                }),
                ActionButton("Verify hash", async () => { await Client!.PostAsync($"/api/models/{selected.Id}/verify", new { }); })));
        }
        return panel;
    }

    private UIElement QueueScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Queue & Logs", "Parent jobs expand into child steps."));
        var pause = PaintButton(new Wpf.Ui.Controls.Button { Content = Vm.QueuePaused ? "Resume" : "Pause", Margin = new Thickness(0, 0, 0, 12) });
        pause.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "QueuePause");
        pause.Click += async (_, _) =>
        {
            await Client!.PostAsync(Vm.QueuePaused ? "/api/queue/resume" : "/api/queue/pause", new { });
            Vm.QueuePaused = !Vm.QueuePaused;
            ScreenHost.Content = QueueScreen();
        };
        panel.Children.Add(pause);
        foreach (var job in Vm.ParentJobs())
            panel.Children.Add(JobCard(job));
        if (!Vm.Jobs.Any())
            panel.Children.Add(Muted("No jobs yet."));

        var filters = new StackPanel { Orientation = Orientation.Horizontal };
        foreach (var source in new[] { "all", "app", "comfy", "tts", "whisper", "ffmpeg", "gpu" })
        {
            var chip = PaintButton(new Wpf.Ui.Controls.Button { Content = source, Margin = new Thickness(0, 0, 6, 8) });
            chip.Click += async (_, _) => { Vm.LogFilter = source; await LoadLogsAsync(); ScreenHost.Content = QueueScreen(); };
            filters.Children.Add(chip);
        }
        foreach (var level in new[] { "all", "info", "warning", "error" })
        {
            var chip = PaintButton(new Wpf.Ui.Controls.Button { Content = level, Margin = new Thickness(0, 0, 6, 8) });
            chip.Click += async (_, _) => { Vm.LogLevel = level; await LoadLogsAsync(); ScreenHost.Content = QueueScreen(); };
            filters.Children.Add(chip);
        }
        panel.Children.Add(filters);
        var search = Field(Vm.LogSearch);
        search.TextChanged += async (_, _) => { Vm.LogSearch = search.Text; await LoadLogsAsync(); };
        var auto = new Wpf.Ui.Controls.ToggleSwitch { Content = "Auto-scroll", IsChecked = Vm.LogAutoScroll };
        auto.Checked += (_, _) => Vm.LogAutoScroll = true;
        auto.Unchecked += (_, _) => Vm.LogAutoScroll = false;
        var export = ActionButton("Export logs", () =>
        {
            if (_exportingLogs) return Task.CompletedTask;
            _exportingLogs = true;
            try
            {
                var dialog = new SaveFileDialog { FileName = "lumen-studio.log", Filter = "Log|*.log" };
                if (dialog.ShowDialog() == true)
                    File.WriteAllText(dialog.FileName, string.Join(Environment.NewLine, Vm.Logs.Select(l => $"{l.LocalTime} {l.Source} {l.Message}")));
            }
            finally { _exportingLogs = false; }
            return Task.CompletedTask;
        });
        export.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "ExportLogs");
        panel.Children.Add(Row(search, auto, export));
        var log = new System.Windows.Controls.TextBox
        {
            IsReadOnly = true,
            Height = 240,
            TextWrapping = TextWrapping.Wrap,
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            FontFamily = new FontFamily("Cascadia Mono, Consolas"),
            Foreground = TextBrush,
            Background = FieldBrush,
            Text = string.Join(Environment.NewLine, Vm.Logs.Select(l => $"{l.LocalTime} [{l.Level}/{l.Source}] {l.Message}")),
        };
        panel.Children.Add(log);
        if (Vm.LogAutoScroll) log.ScrollToEnd();
        return panel;
    }

    private Card JobCard(JobDto job)
    {
        var stack = new StackPanel();
        stack.Children.Add(new System.Windows.Controls.TextBlock { Text = job.Title, FontWeight = FontWeights.SemiBold, FontSize = 15, Foreground = TextBrush });
        stack.Children.Add(Muted($"{job.Model}   {job.Status}   {Formatters.Timing(job)} elapsed   ETA {Formatters.Hms(job.RemainingSeconds)}"));
        stack.Children.Add(new ProgressBar { Minimum = 0, Maximum = 1, Value = Math.Clamp(job.Progress, 0, 1), Height = 6, Margin = new Thickness(0, 6, 0, 6) });
        var actions = new StackPanel { Orientation = Orientation.Horizontal };
        if (job.Status is "running" or "queued" or "paused" or "review")
            actions.Children.Add(ActionButton("Cancel", async () => { await Client!.PostAsync($"/api/jobs/{job.Id}/cancel", new { }); }));
        if (job.Status is "failed" or "cancelled")
            actions.Children.Add(ActionButton("Retry", async () => { await Client!.PostAsync($"/api/jobs/{job.Id}/retry", new { }); }));
        var children = Vm.ChildJobs(job.Id).ToList();
        if (children.Count > 0)
        {
            var expand = ActionButton(_expandedJobs.Contains(job.Id) ? "Hide steps" : "Show steps", () =>
            {
                if (!_expandedJobs.Add(job.Id)) _expandedJobs.Remove(job.Id);
                ScreenHost.Content = QueueScreen();
                return Task.CompletedTask;
            });
            actions.Children.Add(expand);
        }
        stack.Children.Add(actions);
        if (_expandedJobs.Contains(job.Id))
        {
            foreach (var child in children)
            {
                stack.Children.Add(Muted($"    {child.Status}  {child.Title}  {Formatters.Timing(child)} / ~{Formatters.Hms(child.EstimateSeconds)}  {child.StageMessage}"));
            }
        }
        var card = SurfaceCard();
        card.Margin = new Thickness(0, 0, 0, 6);
        card.Padding = new Thickness(8);
        card.Content = stack;
        return card;
    }

    private UIElement SettingsScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Settings", "Every engine path stays configurable."));
        _settingsBoxes.Clear();
        string[] keys = ["comfyui_url", "comfyui_root", "extra_model_paths", "lmstudio_url", "lmstudio_model", "ffmpeg_path", "ffprobe_path", "blender_path", "f5_tts_venv", "voxcpm2_venv", "qwen3_tts_venv", "whisper_venv", "output_dir", "managed_models_dir"];
        foreach (var key in keys)
        {
            panel.Children.Add(Label(key));
            var box = new System.Windows.Controls.TextBox
        {
            Margin = new Thickness(0, 0, 0, 6),
            Foreground = new SolidColorBrush(Color.FromRgb(232, 238, 247)),
            Background = new SolidColorBrush(Color.FromRgb(23, 29, 39)),
        };
            _settingsBoxes[key] = box;
            var row = new DockPanel();
            var browse = PaintButton(new Wpf.Ui.Controls.Button { Content = "Browse" });
            browse.Click += (_, _) =>
            {
                var picked = key.Contains("url") ? null : (key.Contains("path") && !key.Contains("dir") && !key.Contains("root") && !key.Contains("venv") ? PickFile() : PickFolder());
                if (picked != null) box.Text = picked;
            };
            DockPanel.SetDock(browse, Dock.Right);
            row.Children.Add(browse);
            row.Children.Add(box);
            panel.Children.Add(row);
        }
        var mock = new Wpf.Ui.Controls.ToggleSwitch { Content = "Mock engines", IsChecked = App.MockMode };
        panel.Children.Add(mock);
        panel.Children.Add(Row(
            ActionButton("Save settings", async () =>
            {
                var values = _settingsBoxes.ToDictionary(pair => pair.Key, pair => (object?)pair.Value.Text);
                values["mock_engines"] = mock.IsChecked == true;
                await Client!.PutSettingsAsync(values);
            }, primary: true),
            ActionButton("Start ComfyUI", async () => { await Client!.PostAsync("/api/comfy/start", new { }); })));
        panel.Children.Add(Muted($"About Lumen Studio {Vm.Version}"));
        _ = LoadSettingsAsync();
        return panel;
    }

    private async Task LoadSettingsAsync()
    {
        if (Client == null) return;
        var settings = await Client.SettingsAsync();
        foreach (var pair in _settingsBoxes)
        {
            if (settings.TryGetProperty(pair.Key, out var value))
                pair.Value.Text = value.ValueKind == JsonValueKind.String ? value.GetString() : value.ToString();
        }
    }

    private async Task LoadLogsAsync()
    {
        if (Client == null) return;
        var logs = await Client.LogsAsync(Vm.LogFilter, Vm.LogSearch, Vm.LogLevel);
        Vm.Logs.Clear();
        if (!logs.TryGetProperty("lines", out var lines)) return;
        foreach (var line in lines.EnumerateArray())
        {
            Vm.Logs.Add(new LogDto
            {
                Message = line.TryGetProperty("message", out var m) ? m.GetString() ?? "" : "",
                Source = line.TryGetProperty("source", out var s) ? s.GetString() ?? "" : "",
                Level = line.TryGetProperty("level", out var level) ? level.GetString() ?? "" : "",
                LocalTime = line.TryGetProperty("local_time", out var t) ? t.GetString() ?? "" : "",
            });
        }
    }

    private async Task SyncAutoVideoAsync()
    {
        if (Client == null) return;
        var jobs = await Client.JobsAsync();
        var job = jobs?.Jobs.LastOrDefault(j => j.Kind == "autovideo" && j.ParentId == null);
        if (job == null) return;
        _autoJob = job.Id;
        var state = await Client.AutoVideoAsync(job.Id);
        if (!state.TryGetProperty("plan", out var plan) || plan.ValueKind != JsonValueKind.Object) return;
        if (!plan.TryGetProperty("sections", out var sections)) return;
        Vm.Scenes.Clear();
        foreach (var scene in sections.EnumerateArray())
        {
            Vm.Scenes.Add(new SceneDraft
            {
                Id = scene.TryGetProperty("id", out var id) ? id.GetString() ?? "" : "",
                Heading = scene.TryGetProperty("heading", out var heading) ? heading.GetString() ?? "" : "",
                Text = scene.TryGetProperty("text", out var text) ? text.GetString() ?? "" : "",
                VisualPrompt = scene.TryGetProperty("visual_prompt", out var visual) ? visual.GetString() ?? "" : "",
                Duration = scene.TryGetProperty("duration", out var duration) && duration.ValueKind == JsonValueKind.Number ? duration.GetDouble() : 4,
                OnScreenText = scene.TryGetProperty("on_screen_text", out var onscreen) ? onscreen.GetString() ?? "" : "",
            });
        }
    }

    private System.Windows.Controls.Button AssetCard(AssetDto asset, bool selectable = false)
    {
        var card = new System.Windows.Controls.Button
        {
            Width = 188,
            Margin = new Thickness(0, 0, 10, 10),
            Padding = new Thickness(8),
            Background = new SolidColorBrush(Color.FromRgb(30, 38, 51)),
            Foreground = new SolidColorBrush(Color.FromRgb(232, 238, 247)),
            Cursor = Cursors.Hand,
            HorizontalContentAlignment = HorizontalAlignment.Stretch,
            BorderBrush = _selectedAssets.Contains(asset.Id) ? new SolidColorBrush(Color.FromRgb(124, 196, 255)) : Brushes.Transparent,
            BorderThickness = new Thickness(2),
        };
        card.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "AssetCard");
        var stack = new StackPanel();
        var kind = Formatters.MediaKind(asset);
        if (kind is "image" or "video" or "audio" && Client != null)
            stack.Children.Add(Thumb(asset.Path));
        else
            stack.Children.Add(TextPreview(asset));
        stack.Children.Add(new System.Windows.Controls.TextBlock { Text = asset.Label ?? Path.GetFileName(asset.Path), TextTrimming = TextTrimming.CharacterEllipsis, Margin = new Thickness(0, 6, 0, 0), Foreground = TextBrush });
        stack.Children.Add(Muted(asset.Model ?? kind));
        card.Content = stack;
        card.Click += (_, _) =>
        {
            if (selectable)
            {
                if (!_selectedAssets.Add(asset.Id)) _selectedAssets.Remove(asset.Id);
                card.BorderBrush = _selectedAssets.Contains(asset.Id) ? new SolidColorBrush(Color.FromRgb(124, 196, 255)) : Brushes.Transparent;
            }
            else OpenViewer(asset);
        };
        card.MouseDoubleClick += (_, _) => OpenViewer(asset);
        return card;
    }

    private Border TextPreview(AssetDto asset)
    {
        var preview = "Text";
        try
        {
            if (File.Exists(asset.Path))
                preview = string.Join(" ", File.ReadLines(asset.Path).Take(3)).Trim();
        }
        catch { preview = "Text"; }
        if (string.IsNullOrWhiteSpace(preview)) preview = Path.GetFileName(asset.Path);
        var stack = new StackPanel { Margin = new Thickness(8) };
        stack.Children.Add(new System.Windows.Controls.TextBlock { Text = "TXT", FontWeight = FontWeights.SemiBold, Foreground = new SolidColorBrush(Color.FromRgb(124, 196, 255)) });
        stack.Children.Add(new System.Windows.Controls.TextBlock { Text = preview, TextWrapping = TextWrapping.Wrap, MaxHeight = 64, Opacity = 0.85 });
        return new Border { Height = 100, Background = new SolidColorBrush(Color.FromRgb(36, 48, 68)), Child = stack };
    }

    private System.Windows.Controls.Image Thumb(string path)
    {
        var image = new System.Windows.Controls.Image { Height = 100, Stretch = Stretch.UniformToFill };
        if (Client == null) return image;
        try
        {
            var bmp = new BitmapImage();
            bmp.BeginInit();
            bmp.UriSource = new Uri(Client.ThumbUrl(path));
            bmp.CacheOption = BitmapCacheOption.OnLoad;
            bmp.EndInit();
            image.Source = bmp;
        }
        catch { /* thumbnail may not exist yet */ }
        return image;
    }

    public void OpenViewer(AssetDto asset)
    {
        if (Client == null) return;
        var list = _assets.Count > 0 ? _assets : new List<AssetDto> { asset };
        var index = Math.Max(0, list.FindIndex(a => a.Path == asset.Path));
        var viewer = new ViewerWindow(Client, list, index) { Owner = this };
        viewer.ShowDialog();
    }

    private void OnKeyDown(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.K && Keyboard.Modifiers == ModifierKeys.Control)
        {
            PaletteOverlay.Visibility = Visibility.Visible;
            PaletteBox.Focus();
            RefreshPaletteList();
            e.Handled = true;
        }
        if (e.Key == Key.Escape) PaletteOverlay.Visibility = Visibility.Collapsed;
    }

    private void PaletteChanged(object sender, TextChangedEventArgs e) => RefreshPaletteList();

    private void RefreshPaletteList()
    {
        Vm.PaletteQuery = PaletteBox.Text;
        Vm.RefreshPalette();
        PaletteList.Items.Clear();
        foreach (var item in Vm.PaletteMatches) PaletteList.Items.Add(item);
        if (PaletteList.Items.Count > 0) PaletteList.SelectedIndex = 0;
    }

    private async void PaletteKeyDown(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.Enter && PaletteList.SelectedItem is string screen)
        {
            PaletteOverlay.Visibility = Visibility.Collapsed;
            ShowScreen(screen);
            await ReloadScreenAsync();
        }
    }

    private async void PaletteActivate(object sender, MouseButtonEventArgs e)
    {
        if (PaletteList.SelectedItem is string screen)
        {
            PaletteOverlay.Visibility = Visibility.Collapsed;
            ShowScreen(screen);
            await ReloadScreenAsync();
        }
    }

    public async Task CaptureScreensAsync(string directory)
    {
        try { await CaptureScreensCoreAsync(directory); }
        catch (Exception ex)
        {
            File.WriteAllText(Path.Combine(directory, "capture-error.txt"), ex.ToString());
            Application.Current.Shutdown(1);
        }
    }

    private async Task CaptureScreensCoreAsync(string directory)
    {
        Directory.CreateDirectory(directory);
        if (Client != null)
        {
            await Client.PostAsync("/api/generate/image", Vm.ImagePayload());
            for (var i = 0; i < 40 && _assets.Count == 0; i++)
            {
                await Task.Delay(500);
                await LoadAssetsAsync();
            }
        }
        var map = new Dictionary<string, string>
        {
            ["Home"] = "home.png",
            ["Image"] = "image.png",
            ["Video"] = "video.png",
            ["Auto Video"] = "autovideo.png",
            ["Music & Audio"] = "music.png",
            ["Projects"] = "projects.png",
            ["Library"] = "library.png",
            ["Models"] = "models.png",
            ["Queue & Logs"] = "queue.png",
            ["Settings"] = "settings.png",
        };
        foreach (var pair in map)
        {
            ShowScreen(pair.Key);
            await ReloadScreenAsync();
            await Task.Delay(400);
            SavePng(Path.Combine(directory, pair.Value));
        }
        if (_assets.Count > 0)
        {
            var viewer = new ViewerWindow(Client!, _assets, 0) { Owner = this };
            viewer.Show();
            await Task.Delay(500);
            SaveWindow(viewer, Path.Combine(directory, "viewer.png"));
            viewer.Close();
        }
        else SavePng(Path.Combine(directory, "viewer.png"));
        Application.Current.Shutdown();
    }

    private void SavePng(string path) => SaveWindow(this, path);

    private static void SaveWindow(Window window, string path)
    {
        window.UpdateLayout();
        var width = Math.Max(1, (int)window.ActualWidth);
        var height = Math.Max(1, (int)window.ActualHeight);
        var bmp = new RenderTargetBitmap(width, height, 96, 96, PixelFormats.Pbgra32);
        bmp.Render(window);
        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(bmp));
        using var stream = File.Create(path);
        encoder.Save(stream);
    }

    private static AssetDto ReadAsset(JsonElement item) => new()
    {
        Id = item.TryGetProperty("id", out var id) ? id.GetInt32() : 0,
        Kind = item.TryGetProperty("kind", out var kind) ? kind.GetString() ?? "" : "",
        Path = item.TryGetProperty("path", out var path) ? path.GetString() ?? "" : "",
        Prompt = item.TryGetProperty("prompt", out var prompt) ? prompt.GetString() : null,
        Model = item.TryGetProperty("model", out var model) ? model.GetString() : null,
        Label = item.TryGetProperty("label", out var label) ? label.GetString() : null,
        MediaKind = item.TryGetProperty("media_kind", out var media) ? media.GetString() : null,
        ProjectId = item.TryGetProperty("project_id", out var project) && project.ValueKind == JsonValueKind.Number ? project.GetInt32() : null,
        CreatedAt = item.TryGetProperty("created_at", out var created) && created.ValueKind == JsonValueKind.Number ? created.GetDouble() : 0,
    };

    private static ModelDto ReadModel(JsonElement item) => new()
    {
        Id = item.GetProperty("id").GetInt32(),
        Name = item.TryGetProperty("name", out var name) ? name.GetString() ?? "" : "",
        Type = item.TryGetProperty("type", out var type) ? type.GetString() ?? "" : "",
        Path = item.TryGetProperty("path", out var path) ? path.GetString() ?? "" : "",
        SizeGb = item.TryGetProperty("size_gb", out var size) && size.ValueKind == JsonValueKind.Number ? size.GetDouble() : null,
        Drive = item.TryGetProperty("drive", out var drive) ? drive.GetString() : null,
        Status = item.TryGetProperty("status", out var status) ? status.GetString() ?? "" : "",
    };

    private static System.Windows.Controls.TextBlock Heading(string title, string sub)
    {
        var block = new System.Windows.Controls.TextBlock { Text = title, FontSize = 28, FontWeight = FontWeights.SemiBold, Margin = new Thickness(0, 0, 0, 4), Foreground = TextBrush };
        block.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "ScreenTitle");
        return block;
    }

    private static System.Windows.Controls.TextBlock Muted(string text) => new() { Text = text, Opacity = 0.7, Margin = new Thickness(0, 0, 0, 8), TextWrapping = TextWrapping.Wrap, Foreground = TextBrush };
    private static System.Windows.Controls.TextBlock Label(string text) => new() { Text = text, Margin = new Thickness(0, 8, 0, 4), Opacity = 0.75, Foreground = TextBrush };
    private static System.Windows.Controls.TextBox Field(string value) => new()
    {
        Text = value,
        Margin = new Thickness(0, 0, 8, 8),
        MinWidth = 140,
        Foreground = new SolidColorBrush(Color.FromRgb(232, 238, 247)),
        Background = new SolidColorBrush(Color.FromRgb(23, 29, 39)),
    };
    private static System.Windows.Controls.TextBox Area(string id, string value)
    {
        var box = new System.Windows.Controls.TextBox
        {
            Text = value,
            AcceptsReturn = true,
            TextWrapping = TextWrapping.Wrap,
            MinHeight = 72,
            Margin = new Thickness(0, 0, 0, 8),
            Foreground = new SolidColorBrush(Color.FromRgb(232, 238, 247)),
            Background = new SolidColorBrush(Color.FromRgb(23, 29, 39)),
        };
        box.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, id);
        return box;
    }

    private static ComboBox Combo(string id, string[] items, string selected, Action<string> changed)
    {
        var box = new ComboBox
        {
            Margin = new Thickness(0, 0, 8, 8),
            MinWidth = 180,
            Foreground = TextBrush,
            Background = new SolidColorBrush(Color.FromRgb(18, 24, 33)),
            BorderBrush = new SolidColorBrush(Color.FromRgb(44, 56, 74)),
        };
        foreach (var item in items) box.Items.Add(item);
        box.SelectedItem = items.Contains(selected) ? selected : items.FirstOrDefault();
        box.SelectionChanged += (_, _) => { if (box.SelectedItem is string value) changed(value); };
        box.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, id);
        return box;
    }

    private static StackPanel Row(params UIElement[] children)
    {
        var row = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 4, 0, 4) };
        foreach (var child in children) row.Children.Add(child);
        return row;
    }

    private static StackPanel Labeled(string label, UIElement field)
    {
        var stack = new StackPanel { Margin = new Thickness(0, 0, 8, 0) };
        stack.Children.Add(Label(label));
        stack.Children.Add(field);
        return stack;
    }

    private Wpf.Ui.Controls.Button ActionButton(string text, Func<Task> action, bool primary = false)
    {
        var button = PaintButton(new Wpf.Ui.Controls.Button { Content = text, Appearance = primary ? ControlAppearance.Primary : ControlAppearance.Secondary, Margin = new Thickness(0, 0, 8, 8) });
        button.Click += async (_, _) => await action();
        return button;
    }

    private static readonly SolidColorBrush TextBrush = new(Color.FromRgb(232, 238, 247));
    private static readonly SolidColorBrush FieldBrush = new(Color.FromRgb(23, 29, 39));
    private static readonly SolidColorBrush ButtonBrush = new(Color.FromRgb(36, 48, 68));

    private static void PaintNavButtons(DependencyObject root)
    {
        var count = VisualTreeHelper.GetChildrenCount(root);
        for (var i = 0; i < count; i++)
        {
            var child = VisualTreeHelper.GetChild(root, i);
            if (child is Wpf.Ui.Controls.Button button && button.Tag is string)
            {
                button.Foreground = TextBrush;
                button.Background = ButtonBrush;
            }
            PaintNavButtons(child);
        }
    }

    private static Wpf.Ui.Controls.Button PaintButton(Wpf.Ui.Controls.Button button)
    {
        button.Foreground = TextBrush;
        if (button.Appearance != ControlAppearance.Primary)
            button.Background = ButtonBrush;
        return button;
    }

    private static Card SurfaceCard() => new()
    {
        Background = FieldBrush,
        Foreground = TextBrush,
        BorderBrush = new SolidColorBrush(Color.FromRgb(44, 56, 74)),
    };

    private static int ParseInt(string text, int fallback) => int.TryParse(text, out var value) ? value : fallback;
    private static double ParseDouble(string text, double fallback) => double.TryParse(text, out var value) ? value : fallback;
    private static string? PickFolder()
    {
        var dialog = new OpenFolderDialog { Title = "Choose a folder" };
        return dialog.ShowDialog() == true ? dialog.FolderName : null;
    }
    private static string? PickFile(string filter = "All|*.*")
    {
        var dialog = new OpenFileDialog { Filter = filter };
        return dialog.ShowDialog() == true ? dialog.FileName : null;
    }
}
