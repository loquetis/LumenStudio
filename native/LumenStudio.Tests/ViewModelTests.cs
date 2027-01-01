using LumenStudio.Core;

namespace LumenStudio.Tests;

public class ViewModelTests
{
    [Fact]
    public void Navigate_switches_known_screens_only()
    {
        var vm = new MainViewModel();
        vm.Navigate("Image");
        Assert.Equal("Image", vm.CurrentScreen);
        vm.Navigate("NotAScreen");
        Assert.Equal("Image", vm.CurrentScreen);
    }

    [Fact]
    public void Palette_enter_jumps_to_first_match()
    {
        var vm = new MainViewModel { PaletteQuery = "mod" };
        Assert.True(vm.JumpPalette());
        Assert.Equal("Models", vm.CurrentScreen);
        Assert.False(vm.PaletteOpen);
    }

    [Fact]
    public void Job_strip_shows_elapsed_and_remaining()
    {
        var vm = new MainViewModel();
        vm.ApplyQueue(new QueueDto
        {
            Running = new JobDto { Title = "Image", Progress = 0.4, ElapsedSeconds = 12, RemainingSeconds = 18 },
            Jobs = [new JobDto { Title = "Image", Status = "running" }],
        });
        Assert.Contains("00:12", vm.JobStrip);
        Assert.Contains("00:18", vm.JobStrip);
        Assert.Equal(0.4, vm.JobProgress);
    }

    [Fact]
    public void Missing_job_timing_renders_as_a_dash()
    {
        Assert.Equal("—", Formatters.Timing(new JobDto { ElapsedSeconds = 0, StartedAt = null }));
        Assert.Equal("00:12", Formatters.Timing(new JobDto { ElapsedSeconds = 12, StartedAt = 1 }));
    }

    [Fact]
    public void Voice_and_transcribe_payloads_use_their_own_fields()
    {
        var vm = new MainViewModel { VoiceText = "Speak this line.", MusicDescription = "lo-fi beat", WhisperPath = @"C:\clip.wav" };
        Assert.Equal("Speak this line.", vm.VoicePayload()["text"]);
        Assert.Equal(@"C:\clip.wav", vm.TranscribePayload()["path"]);
    }

    [Fact]
    public void Formatters_cover_gpu_time_and_media_kind()
    {
        Assert.Equal("01:05", Formatters.Hms(65));
        Assert.Equal("GPU n/a", Formatters.GpuLabel(null));
        Assert.Equal("GPU 1.50 / 8.00 GB", Formatters.GpuLabel(new GpuDto { Available = true, VramUsedGb = 1.5, VramTotalGb = 8 }));
        Assert.Equal("image", Formatters.MediaKind(new AssetDto { Path = "fox.png" }));
        Assert.Equal("audio", Formatters.MediaKind(new AssetDto { Path = "take.flac" }));
        Assert.Equal("text", Formatters.MediaKind(new AssetDto { Path = "notes.txt" }));
    }

    [Fact]
    public void Image_payload_includes_advanced_controls()
    {
        var vm = new MainViewModel
        {
            ImageModel = "z-image-turbo",
            ImageSampler = "dpmpp_2m",
            ImageScheduler = "karras",
            ImageSteps = 8,
            ImageGuidance = 1.5,
            ImageSeed = 42,
            ImageCount = 3,
            ImageNegative = "blur",
            ImageLora = "cinematic",
            ImageLoraWeight = 0.7,
            ImageUpscaler = "realesrgan-x4plus",
        };
        vm.ApplySizePreset("16:9");
        var payload = vm.ImagePayload();
        Assert.Equal("z-image-turbo", payload["model"]);
        Assert.Equal("dpmpp_2m", payload["sampler"]);
        Assert.Equal("karras", payload["scheduler"]);
        Assert.Equal(8, payload["steps"]);
        Assert.Equal(42, payload["seed"]);
        Assert.Equal(3, payload["count"]);
        Assert.Equal(1280, payload["width"]);
        Assert.Equal(736, payload["height"]);
        Assert.Contains("cinematic", payload["lora"]?.ToString());
        Assert.Equal("blur", payload["negative"]);
    }

    [Fact]
    public void Locked_seed_does_not_change_on_randomize()
    {
        var vm = new MainViewModel { ImageSeed = 7, ImageSeedLocked = true };
        vm.RandomizeImageSeed();
        Assert.Equal(7, vm.ImageSeed);
        vm.ImageSeedLocked = false;
        vm.RandomizeImageSeed();
        Assert.NotEqual(-1, vm.ImageSeed);
    }

    [Fact]
    public void Video_music_voice_and_whisper_payloads_carry_options()
    {
        var vm = new MainViewModel
        {
            VideoModel = "ltx-2.5",
            VideoFrames = 65,
            VideoFps = 24,
            VideoMotion = "orbit",
            MusicGenre = "Jazz",
            MusicInstrumental = true,
            MusicLength = 45,
            MusicSeed = 9,
            VoiceEngine = "qwen3-tts",
            VoiceRef = "previous",
            VoiceSpeed = 1.2,
            WhisperModel = "medium",
            WhisperLanguage = "fr",
        };
        Assert.Equal(65, vm.VideoPayload()["frames"]);
        Assert.Equal(24, vm.VideoPayload()["fps"]);
        Assert.Equal("orbit", vm.VideoPayload()["motion"]);
        Assert.Equal("Jazz", vm.MusicPayload()["genre"]);
        Assert.Equal(true, vm.MusicPayload()["instrumental"]);
        Assert.Equal(9, vm.MusicPayload()["seed"]);
        Assert.Equal("previous", vm.VoicePayload()["voice_ref"]);
        Assert.Equal(1.2, vm.VoicePayload()["speed"]);
        Assert.Equal("medium", vm.TranscribePayload()["model"]);
        Assert.Equal("fr", vm.TranscribePayload()["language"]);
    }

    [Fact]
    public void Library_filters_and_scene_reorder()
    {
        var vm = new MainViewModel { LibraryKind = "image", LibrarySearch = "fox", LibrarySort = "name" };
        vm.Assets.Add(new AssetDto { Id = 1, Kind = "image", Label = "red fox", Model = "flux2-klein", Path = "a.png", CreatedAt = 2 });
        vm.Assets.Add(new AssetDto { Id = 2, Kind = "video", Label = "clip", Model = "wan", Path = "b.mp4", CreatedAt = 3 });
        vm.Assets.Add(new AssetDto { Id = 3, Kind = "image", Label = "owl", Model = "flux2-klein", Path = "c.png", CreatedAt = 1 });
        var filtered = vm.FilteredAssets().ToList();
        Assert.Single(filtered);
        Assert.Equal("red fox", filtered[0].Label);

        vm.Scenes.Add(new SceneDraft { Id = "s01", Text = "One." });
        vm.Scenes.Add(new SceneDraft { Id = "s02", Text = "Two." });
        vm.MoveScene(0, 1);
        Assert.Equal("s02", vm.Scenes[0].Id);
    }

    [Fact]
    public void Auto_video_payload_keeps_review_toggle()
    {
        var vm = new MainViewModel { AutoTopic = "bread", AutoFullyAutomatic = false, AutoLength = 45 };
        var payload = vm.AutoVideoPayload();
        Assert.Equal("bread", payload["topic"]);
        Assert.Equal(false, payload["fully_automatic"]);
        Assert.Equal(45, payload["length_seconds"]);
    }

    [Fact]
    public void Parent_jobs_exclude_child_steps()
    {
        var vm = new MainViewModel();
        vm.ApplyQueue(new QueueDto
        {
            Jobs =
            [
                new JobDto { Id = 1, Title = "Auto", ParentId = null },
                new JobDto { Id = 2, Title = "Scene", ParentId = 1 },
            ],
        });
        Assert.Single(vm.ParentJobs());
        Assert.Single(vm.ChildJobs(1));
    }
}
