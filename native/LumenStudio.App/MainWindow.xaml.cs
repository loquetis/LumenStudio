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

namespace LumenStudio.App;

public partial class MainWindow : Window
{
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(1.2) };
    private readonly List<AssetDto> _assets = new();
    private int? _autoJob;
    private JsonElement? _autoPlan;
    private string _logSource = "all";
    private int? _selectedModel;
    private readonly Dictionary<string, TextBox> _settingsBoxes = new();

    public MainWindow()
    {
        InitializeComponent();
        WindowPlacement.Restore(this);
        _timer.Tick += async (_, _) => await RefreshLiveAsync();
        Loaded += (_, _) =>
        {
            ShowScreen("Home");
            _timer.Start();
        };
        Closing += (_, _) => WindowPlacement.Save(this);
    }

    public async Task RefreshAllAsync()
    {
        VersionLabel.Text = App.ViewModel.Version;
        Title = $"Lumen Studio {App.ViewModel.Version}";
        await RefreshLiveAsync();
        await ReloadScreenAsync();
    }

    private EngineClient? Client => App.ViewModel.Client;

    private async void NavClick(object sender, RoutedEventArgs e)
    {
        if (sender is Button button && button.Tag is string screen)
        {
            ShowScreen(screen);
            await ReloadScreenAsync();
        }
    }

    public void ShowScreen(string screen)
    {
        App.ViewModel.Navigate(screen);
        ScreenHost.Content = BuildScreen(screen);
    }

    private async Task ReloadScreenAsync()
    {
        if (Client == null) return;
        try
        {
            var screen = App.ViewModel.CurrentScreen;
            if (screen is "Home" or "Library" or "Projects" or "Queue & Logs")
            {
                var library = await Client.LibraryAsync();
                _assets.Clear();
                if (library.TryGetProperty("assets", out var assets))
                {
                    foreach (var item in assets.EnumerateArray())
                        _assets.Add(ReadAsset(item));
                }
            }
            if (screen == "Models")
            {
                var models = await Client.ModelsAsync();
                App.ViewModel.Models.Clear();
                if (models.TryGetProperty("models", out var list))
                {
                    foreach (var item in list.EnumerateArray())
                        App.ViewModel.Models.Add(ReadModel(item));
                }
            }
            if (screen == "Projects")
            {
                var projects = await Client.ProjectsAsync();
                App.ViewModel.Projects.Clear();
                if (projects.TryGetProperty("projects", out var list))
                {
                    foreach (var item in list.EnumerateArray())
                    {
                        App.ViewModel.Projects.Add(new ProjectDto
                        {
                            Id = item.GetProperty("id").GetInt32(),
                            Name = item.GetProperty("name").GetString() ?? "",
                            Kind = item.TryGetProperty("kind", out var kind) ? kind.GetString() : "",
                            AssetCount = item.TryGetProperty("asset_count", out var count) ? count.GetInt32() : 0,
                        });
                    }
                }
            }
            if (screen == "Queue & Logs")
                await LoadLogsAsync();
            if (screen == "Auto Video")
                await SyncAutoVideoAsync();
            ScreenHost.Content = BuildScreen(screen);
        }
        catch (Exception ex)
        {
            App.ViewModel.StatusText = ex.Message;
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
            App.ViewModel.ApplyQueue(queue);
            JobStrip.Text = App.ViewModel.JobStrip;
            JobBar.Value = App.ViewModel.JobProgress;
            if (queue?.Running != null)
            {
                TaskProgress.ProgressState = System.Windows.Shell.TaskbarItemProgressState.Normal;
                TaskProgress.ProgressValue = Math.Clamp(queue.Running.Progress, 0.02, 1);
            }
            else
            {
                TaskProgress.ProgressState = System.Windows.Shell.TaskbarItemProgressState.None;
            }
            MaybeNotify(queue);
            if (App.ViewModel.CurrentScreen == "Queue & Logs")
                await LoadLogsAsync();
            if (App.ViewModel.CurrentScreen == "Auto Video" && _autoJob != null)
                await SyncAutoVideoAsync();
        }
        catch
        {
            GpuLabel.Text = "Engine offline";
        }
    }

    private static void ShowToast(string title, string body)
    {
        var safeTitle = title.Replace("'", "''");
        var safeBody = body.Replace("'", "''");
        var script =
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null; " +
            "$xml = New-Object Windows.Data.Xml.Dom.XmlDocument; " +
            "$xml.LoadXml('<toast><visual><binding template=\"ToastGeneric\"><text>" + safeTitle + "</text><text>" + safeBody + "</text></binding></visual></toast>'); " +
            "$toast = New-Object Windows.UI.Notifications.ToastNotification $xml; " +
            "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('LumenStudio').Show($toast)";
        Process.Start(new ProcessStartInfo
        {
            FileName = "powershell.exe",
            Arguments = "-NoProfile -WindowStyle Hidden -Command \"" + script.Replace("\"", "\\\"") + "\"",
            UseShellExecute = false,
            CreateNoWindow = true,
        });
    }

    private string? _lastDone;

    private void MaybeNotify(QueueDto? queue)
    {
        var done = queue?.Jobs.LastOrDefault(j => j.Status == "done" && j.ParentId == null);
        if (done == null) return;
        var key = done.Id.ToString();
        if (_lastDone == null) { _lastDone = key; return; }
        if (_lastDone == key) return;
        _lastDone = key;
        try
        {
            ShowToast("Lumen Studio", done.Title + " finished");
        }
        catch
        {
            // Toasts are optional on locked-down CI images.
        }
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
        panel.Children.Add(Heading("Home", "Local image, video, music and voice on this PC."));
        var cards = new WrapPanel();
        foreach (var asset in _assets.Take(8))
            cards.Children.Add(AssetCard(asset));
        panel.Children.Add(cards);
        if (_assets.Count == 0)
            panel.Children.Add(Muted("No outputs yet. Generate an image or run Auto Video."));
        return panel;
    }

    private UIElement ImageScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Image", "Generate, edit or upscale. One GPU job at a time."));
        var model = Combo("ImageModel", ["flux2-klein", "z-image-turbo", "juggernaut-xi", "pony-realism", "flux1-dev-gguf"], App.ViewModel.ImageModel);
        var prompt = Area("ImagePrompt", App.ViewModel.ImagePrompt);
        var negative = Field("Negative prompt", "");
        var seed = Field("Seed", "-1");
        var count = Field("Count", "1");
        var steps = Field("Steps", "4");
        var generate = new Button { Content = "Generate", Style = (Style)FindResource("PrimaryButton") };
        generate.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "GenerateImage");
        generate.Click += async (_, _) =>
        {
            App.ViewModel.ImagePrompt = prompt.Text;
            App.ViewModel.ImageModel = model.SelectedItem?.ToString() ?? "flux2-klein";
            await Client!.PostAsync("/api/generate/image", new Dictionary<string, object?>
            {
                ["model"] = App.ViewModel.ImageModel,
                ["prompt"] = prompt.Text,
                ["negative"] = negative.Text,
                ["width"] = 768,
                ["height"] = 768,
                ["seed"] = int.TryParse(seed.Text, out var s) ? s : -1,
                ["count"] = int.TryParse(count.Text, out var c) ? c : 1,
                ["steps"] = int.TryParse(steps.Text, out var st) ? st : 4,
            });
            JobStrip.Text = "Image queued";
        };
        var upscale = new Button { Content = "Upscale last" };
        upscale.Click += async (_, _) =>
        {
            var last = _assets.FirstOrDefault(a => Formatters.MediaKind(a) == "image");
            if (last == null) return;
            await Client!.PostAsync("/api/generate/upscale", new { path = last.Path, scale = 2 });
        };
        panel.Children.Add(Label("Model")); panel.Children.Add(model);
        panel.Children.Add(Label("Prompt")); panel.Children.Add(prompt);
        panel.Children.Add(Label("Negative prompt")); panel.Children.Add(negative);
        panel.Children.Add(Row(seed, count, steps));
        panel.Children.Add(Row(generate, upscale));
        return panel;
    }

    private UIElement VideoScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Video", "Wan 2.2, LTX-Video, FramePack and LTX-2.5."));
        var model = Combo("VideoModel", ["wan-2.2-ti2v-5b", "ltx-video-2b", "framepack", "ltx-2.5"], App.ViewModel.VideoModel);
        var prompt = Area("VideoPrompt", App.ViewModel.VideoPrompt);
        var frames = Field("Frames", "49");
        var generate = new Button { Content = "Generate clip", Style = (Style)FindResource("PrimaryButton") };
        generate.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "GenerateVideo");
        generate.Click += async (_, _) =>
        {
            await Client!.PostAsync("/api/generate/video", new Dictionary<string, object?>
            {
                ["model"] = model.SelectedItem?.ToString(),
                ["prompt"] = prompt.Text,
                ["frames"] = int.TryParse(frames.Text, out var f) ? f : 49,
                ["width"] = 832,
                ["height"] = 480,
                ["steps"] = 20,
            });
        };
        panel.Children.Add(Label("Model")); panel.Children.Add(model);
        panel.Children.Add(Label("Prompt")); panel.Children.Add(prompt);
        panel.Children.Add(Label("Frames")); panel.Children.Add(frames);
        panel.Children.Add(Muted("Timeline: V1 picture · A1 narration · A2 music · T1 captions"));
        panel.Children.Add(generate);
        return panel;
    }

    private UIElement AutoVideoScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Auto Video", "Topic to script, scenes, narration, music, captions and an MP4."));
        var topic = Field("Topic", App.ViewModel.AutoTopic);
        topic.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "AutoTopic");
        var length = Field("Length seconds", "30");
        var style = Field("Style", "clear and cinematic");
        var auto = new CheckBox { Content = "Fully automatic (skip review)" };
        var create = new Button { Content = "Create video", Style = (Style)FindResource("PrimaryButton") };
        create.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "CreateAutoVideo");
        create.Click += async (_, _) =>
        {
            App.ViewModel.AutoTopic = topic.Text;
            var job = await Client!.PostAsync("/api/autovideo/start", new Dictionary<string, object?>
            {
                ["topic"] = topic.Text,
                ["length_seconds"] = int.TryParse(length.Text, out var n) ? n : 30,
                ["style"] = style.Text,
                ["fully_automatic"] = auto.IsChecked == true,
                ["music"] = true,
                ["captions"] = true,
            });
            _autoJob = job.GetProperty("id").GetInt32();
            await SyncAutoVideoAsync();
            ScreenHost.Content = AutoVideoScreen();
        };
        var approve = new Button { Content = "Approve script" };
        approve.Click += async (_, _) =>
        {
            if (_autoJob == null || _autoPlan == null) return;
            await Client!.PostAsync($"/api/autovideo/{_autoJob}/approve", new { plan = JsonSerializer.Deserialize<Dictionary<string, object>>(_autoPlan.Value.GetRawText()) });
        };
        panel.Children.Add(Label("Topic or subject")); panel.Children.Add(topic);
        panel.Children.Add(Row(length, style));
        panel.Children.Add(auto);
        panel.Children.Add(Row(create, approve));
        if (_autoPlan != null && _autoPlan.Value.TryGetProperty("sections", out var sections))
        {
            foreach (var scene in sections.EnumerateArray())
            {
                var box = new Border { Background = (Brush)FindResource("CardBrush"), Padding = new Thickness(10), Margin = new Thickness(0, 0, 0, 8), CornerRadius = new CornerRadius(8) };
                var stack = new StackPanel();
                stack.Children.Add(new TextBlock { Text = scene.TryGetProperty("heading", out var h) ? h.GetString() : "Scene", FontWeight = FontWeights.SemiBold });
                stack.Children.Add(new TextBox { Text = scene.TryGetProperty("text", out var t) ? t.GetString() : "", TextWrapping = TextWrapping.Wrap, AcceptsReturn = true, MinHeight = 60 });
                stack.Children.Add(new TextBox { Text = scene.TryGetProperty("visual_prompt", out var v) ? v.GetString() : "", TextWrapping = TextWrapping.Wrap });
                box.Child = stack;
                panel.Children.Add(box);
            }
        }
        else panel.Children.Add(Muted("The editable script review appears here after the plan is written."));
        return panel;
    }

    private UIElement MusicScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Music & Audio", "ACE-Step, Stable Audio, voice clone and whisper."));
        var model = Combo("MusicModel", ["ace-step-1.5-turbo", "stable-audio-open", "f5-tts", "voxcpm2", "qwen3-tts"], App.ViewModel.MusicModel);
        var desc = Field("Description", App.ViewModel.MusicDescription);
        var length = Field("Length", "25");
        var make = new Button { Content = "Make music", Style = (Style)FindResource("PrimaryButton") };
        make.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "MakeMusic");
        make.Click += async (_, _) =>
        {
            await Client!.PostAsync("/api/generate/music", new Dictionary<string, object?>
            {
                ["model"] = model.SelectedItem?.ToString(),
                ["description"] = desc.Text,
                ["length"] = double.TryParse(length.Text, out var n) ? n : 25,
                ["takes"] = 1,
                ["instrumental"] = true,
            });
        };
        var voice = new Button { Content = "Generate voice-over" };
        voice.Click += async (_, _) => await Client!.PostAsync("/api/generate/voice", new { engine = "f5-tts", text = desc.Text, model = "f5-tts" });
        var transcribe = new Button { Content = "Transcribe" };
        transcribe.Click += async (_, _) => await Client!.PostAsync("/api/generate/transcribe", new { path = "", model = "whisper-small" });
        panel.Children.Add(Label("Model")); panel.Children.Add(model);
        panel.Children.Add(Label("Description")); panel.Children.Add(desc);
        panel.Children.Add(Label("Length")); panel.Children.Add(length);
        panel.Children.Add(Row(make, voice, transcribe));
        return panel;
    }

    private UIElement ProjectsScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Projects", "Named groups of outputs."));
        var name = Field("Project name", "New project");
        var create = new Button { Content = "Create project", Style = (Style)FindResource("PrimaryButton") };
        create.Click += async (_, _) =>
        {
            await Client!.PostAsync("/api/projects", new { name = name.Text, kind = "mixed" });
            await ReloadScreenAsync();
        };
        panel.Children.Add(name);
        panel.Children.Add(create);
        foreach (var project in App.ViewModel.Projects)
            panel.Children.Add(new TextBlock { Text = $"{project.Name}  ·  {project.Kind}  ·  {project.AssetCount} assets", Margin = new Thickness(0, 4, 0, 4) });
        return panel;
    }

    private UIElement LibraryScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Library", "Every registered output. Click a card to open the viewer."));
        var search = Field("Search", App.ViewModel.LibrarySearch);
        var find = new Button { Content = "Search" };
        find.Click += async (_, _) =>
        {
            App.ViewModel.LibrarySearch = search.Text;
            if (Client == null) return;
            var library = await Client.LibraryAsync(search.Text);
            _assets.Clear();
            if (library.TryGetProperty("assets", out var assets))
                foreach (var item in assets.EnumerateArray()) _assets.Add(ReadAsset(item));
            ScreenHost.Content = LibraryScreen();
        };
        panel.Children.Add(Row(search, find));
        var wrap = new WrapPanel();
        foreach (var asset in _assets) wrap.Children.Add(AssetCard(asset));
        panel.Children.Add(wrap);
        return panel;
    }

    private UIElement ModelsScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Models", "Scan any drive, unlink or delete, move, and sync extra_model_paths.yaml."));
        var add = new Button { Content = "Add folder", Style = (Style)FindResource("PrimaryButton") };
        add.Click += async (_, _) =>
        {
            var path = PickFolder();
            if (path == null) return;
            await Client!.PostAsync("/api/models/storage", new { path });
            await Client.PostAsync("/api/models/scan", new { });
            await ReloadScreenAsync();
        };
        var scan = new Button { Content = "Scan folders" };
        scan.Click += async (_, _) => { await Client!.PostAsync("/api/models/scan", new { }); await ReloadScreenAsync(); };
        var yaml = new Button { Content = "Sync YAML" };
        yaml.Click += async (_, _) => await Client!.PostAsync("/api/models/yaml-sync", new { });
        panel.Children.Add(Row(add, scan, yaml));
        foreach (var model in App.ViewModel.Models)
        {
            var row = new Button { Content = $"{model.Name}   {model.Type}   {model.SizeGb:0.00} GB   {model.Drive}   {model.Status}", HorizontalContentAlignment = HorizontalAlignment.Left };
            row.Click += (_, _) => { _selectedModel = model.Id; ScreenHost.Content = ModelsScreen(); };
            panel.Children.Add(row);
        }
        var selected = App.ViewModel.Models.FirstOrDefault(m => m.Id == _selectedModel);
        if (selected != null)
        {
            panel.Children.Add(Muted(selected.Path));
            var unlink = new Button { Content = "Unlink" };
            unlink.Click += async (_, _) => { await Client!.PostAsync($"/api/models/{selected.Id}/unlink", new { }); await ReloadScreenAsync(); };
            var delete = new Button { Content = "Delete file…" };
            delete.Click += async (_, _) =>
            {
                if (MessageBox.Show($"Delete {selected.Name} to the Recycle Bin?", "Lumen Studio", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                await Client!.PostAsync($"/api/models/{selected.Id}/delete", new { confirm = true });
                await ReloadScreenAsync();
            };
            var move = new Button { Content = "Move to…" };
            move.Click += async (_, _) =>
            {
                var target = PickFolder();
                if (target == null) return;
                await Client!.PostAsync($"/api/models/{selected.Id}/move", new { target });
                await ReloadScreenAsync();
            };
            var verify = new Button { Content = "Verify hash" };
            verify.Click += async (_, _) => await Client!.PostAsync($"/api/models/{selected.Id}/verify", new { });
            panel.Children.Add(Row(unlink, delete, move, verify));
        }
        return panel;
    }

    private UIElement QueueScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Queue & Logs", "Parent and child jobs, timers, and the live console."));
        var pause = new Button { Content = "Pause / resume" };
        pause.Click += async (_, _) =>
        {
            var queue = await Client!.JobsAsync();
            await Client.PostAsync(queue?.Paused == true ? "/api/queue/resume" : "/api/queue/pause", new { });
        };
        panel.Children.Add(pause);
        foreach (var job in App.ViewModel.Jobs)
        {
            var indent = job.ParentId == null ? "" : "    ";
            var line = new TextBlock
            {
                Text = $"{indent}{job.Status}  {job.Title}  {Formatters.Hms(job.ElapsedSeconds)} / ~{Formatters.Hms(job.EstimateSeconds)}  {job.StageMessage}",
                Margin = new Thickness(0, 3, 0, 3),
            };
            panel.Children.Add(line);
            var output = job.OutputPaths?.FirstOrDefault();
            if (!string.IsNullOrWhiteSpace(output))
                panel.Children.Add(AssetCard(new AssetDto { Path = output, Kind = job.Kind, Label = job.Title, Model = job.Model }));
        }
        var filters = new StackPanel { Orientation = Orientation.Horizontal };
        foreach (var source in new[] { "all", "app", "comfy", "tts", "whisper", "ffmpeg", "gpu" })
        {
            var chip = new Button { Content = source };
            chip.Click += async (_, _) => { _logSource = source; await LoadLogsAsync(); ScreenHost.Content = QueueScreen(); };
            filters.Children.Add(chip);
        }
        var export = new Button { Content = "Export logs" };
        export.Click += (_, _) =>
        {
            var dialog = new SaveFileDialog { FileName = "lumen-studio.log", Filter = "Log|*.log" };
            if (dialog.ShowDialog() == true)
                File.WriteAllText(dialog.FileName, string.Join(Environment.NewLine, App.ViewModel.Logs.Select(l => $"{l.LocalTime} {l.Source} {l.Message}")));
        };
        filters.Children.Add(export);
        panel.Children.Add(filters);
        var log = new TextBox { IsReadOnly = true, Height = 220, TextWrapping = TextWrapping.Wrap, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, FontFamily = new FontFamily("Consolas") };
        log.Text = string.Join(Environment.NewLine, App.ViewModel.Logs.Select(l => $"{l.LocalTime} [{l.Source}] {l.Message}"));
        panel.Children.Add(log);
        return panel;
    }

    private UIElement SettingsScreen()
    {
        var panel = new StackPanel();
        panel.Children.Add(Heading("Settings", "Paths stay configurable. Nothing is hard-coded as the only option."));
        _settingsBoxes.Clear();
        string[] keys = ["comfyui_url", "comfyui_root", "extra_model_paths", "lmstudio_url", "lmstudio_model", "ffmpeg_path", "ffprobe_path", "blender_path", "f5_tts_venv", "voxcpm2_venv", "qwen3_tts_venv", "whisper_venv", "output_dir", "managed_models_dir"];
        foreach (var key in keys)
        {
            panel.Children.Add(Label(key));
            var box = new TextBox { Margin = new Thickness(0, 0, 0, 6) };
            _settingsBoxes[key] = box;
            var row = new DockPanel();
            if (key.Contains("root") || key.Contains("dir") || key.Contains("venv") || key.Contains("path") || key.Contains("paths"))
            {
                var browse = new Button { Content = "Browse" };
                browse.Click += (_, _) =>
                {
                    var picked = key.Contains("path") && !key.Contains("dir") && !key.Contains("root") && !key.Contains("venv") && !key.Contains("paths")
                        ? PickFile()
                        : PickFolder();
                    if (picked != null) box.Text = picked;
                };
                DockPanel.SetDock(browse, Dock.Right);
                row.Children.Add(browse);
            }
            row.Children.Add(box);
            panel.Children.Add(row);
        }
        var mock = new CheckBox { Content = "Mock engines", IsChecked = App.MockMode };
        var save = new Button { Content = "Save settings", Style = (Style)FindResource("PrimaryButton") };
        save.Click += async (_, _) =>
        {
            var values = _settingsBoxes.ToDictionary(pair => pair.Key, pair => (object?)pair.Value.Text);
            values["mock_engines"] = mock.IsChecked == true;
            await Client!.PutSettingsAsync(values);
        };
        var comfy = new Button { Content = "Start ComfyUI" };
        comfy.Click += async (_, _) => await Client!.PostAsync("/api/comfy/start", new { });
        panel.Children.Add(mock);
        panel.Children.Add(Row(save, comfy));
        panel.Children.Add(Muted($"About Lumen Studio {App.ViewModel.Version}"));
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
        var logs = await Client.LogsAsync(_logSource);
        App.ViewModel.Logs.Clear();
        if (!logs.TryGetProperty("lines", out var lines)) return;
        foreach (var line in lines.EnumerateArray())
        {
            App.ViewModel.Logs.Add(new LogDto
            {
                Message = line.TryGetProperty("message", out var m) ? m.GetString() ?? "" : "",
                Source = line.TryGetProperty("source", out var s) ? s.GetString() ?? "" : "",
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
        if (state.TryGetProperty("plan", out var plan) && plan.ValueKind == JsonValueKind.Object)
            _autoPlan = plan;
    }

    private Button AssetCard(AssetDto asset)
    {
        var card = new Button
        {
            Width = 180,
            Margin = new Thickness(0, 0, 10, 10),
            Padding = new Thickness(8),
            Background = (Brush)FindResource("CardBrush"),
            Cursor = Cursors.Hand,
            HorizontalContentAlignment = HorizontalAlignment.Stretch,
        };
        card.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "AssetCard");
        var stack = new StackPanel();
        var kind = Formatters.MediaKind(asset);
        if (kind is "image" or "video" or "audio" && Client != null)
        {
            var image = new Image { Height = 100, Stretch = Stretch.UniformToFill };
            try
            {
                var bmp = new BitmapImage();
                bmp.BeginInit();
                bmp.UriSource = new Uri(Client.ThumbUrl(asset.Path));
                bmp.CacheOption = BitmapCacheOption.OnLoad;
                bmp.EndInit();
                image.Source = bmp;
            }
            catch { /* thumbnail may not exist yet */ }
            stack.Children.Add(image);
        }
        else
        {
            stack.Children.Add(new Border { Height = 100, Background = new SolidColorBrush(Color.FromRgb(36, 48, 68)), Child = new TextBlock { Text = kind.ToUpperInvariant(), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center } });
        }
        stack.Children.Add(new TextBlock { Text = asset.Label ?? Path.GetFileName(asset.Path), TextTrimming = TextTrimming.CharacterEllipsis, Margin = new Thickness(0, 6, 0, 0) });
        stack.Children.Add(new TextBlock { Text = asset.Model ?? kind, Foreground = (Brush)FindResource("MutedBrush"), FontSize = 12 });
        card.Content = stack;
        card.Click += (_, _) => OpenViewer(asset);
        return card;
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
        App.ViewModel.PaletteQuery = PaletteBox.Text;
        App.ViewModel.RefreshPalette();
        PaletteList.Items.Clear();
        foreach (var item in App.ViewModel.PaletteMatches) PaletteList.Items.Add(item);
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
        try
        {
            await CaptureScreensCoreAsync(directory);
        }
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
            await Client.PostAsync("/api/generate/image", App.ViewModel.ImagePayload());
            for (var i = 0; i < 40 && _assets.Count == 0; i++)
            {
                await Task.Delay(500);
                var library = await Client.LibraryAsync();
                if (library.TryGetProperty("assets", out var assets))
                {
                    _assets.Clear();
                    foreach (var item in assets.EnumerateArray())
                        _assets.Add(ReadAsset(item));
                }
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

    private static TextBlock Heading(string title, string sub)
    {
        var block = new TextBlock { Text = title, FontSize = 28, FontWeight = FontWeights.SemiBold, Margin = new Thickness(0, 0, 0, 4) };
        block.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, "ScreenTitle");
        return block;
    }

    private static TextBlock Muted(string text) => new() { Text = text, Foreground = new SolidColorBrush(Color.FromRgb(147, 160, 181)), Margin = new Thickness(0, 0, 0, 10), TextWrapping = TextWrapping.Wrap };
    private static TextBlock Label(string text) => new() { Text = text, Margin = new Thickness(0, 8, 0, 4), Foreground = new SolidColorBrush(Color.FromRgb(147, 160, 181)) };
    private static TextBox Field(string _, string value) => new() { Text = value, Margin = new Thickness(0, 0, 8, 8), MinWidth = 180 };
    private static TextBox Area(string id, string value)
    {
        var box = new TextBox { Text = value, AcceptsReturn = true, TextWrapping = TextWrapping.Wrap, MinHeight = 80, Margin = new Thickness(0, 0, 0, 8) };
        box.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, id);
        return box;
    }
    private static ComboBox Combo(string id, string[] items, string selected)
    {
        var box = new ComboBox { Margin = new Thickness(0, 0, 0, 8), MinWidth = 240 };
        foreach (var item in items) box.Items.Add(item);
        box.SelectedItem = selected;
        box.SetValue(System.Windows.Automation.AutomationProperties.AutomationIdProperty, id);
        return box;
    }
    private static StackPanel Row(params UIElement[] children)
    {
        var row = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 4, 0, 4) };
        foreach (var child in children) row.Children.Add(child);
        return row;
    }

    private static string? PickFolder()
    {
        var dialog = new OpenFolderDialog { Title = "Choose a folder" };
        return dialog.ShowDialog() == true ? dialog.FolderName : null;
    }

    private static string? PickFile()
    {
        var dialog = new OpenFileDialog();
        return dialog.ShowDialog() == true ? dialog.FileName : null;
    }
}
