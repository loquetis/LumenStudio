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
    public void Payloads_use_selected_models()
    {
        var vm = new MainViewModel { ImageModel = "z-image-turbo", VideoModel = "ltx-2.5", MusicModel = "stable-audio-open" };
        Assert.Equal("z-image-turbo", vm.ImagePayload()["model"]);
        Assert.Equal("ltx-2.5", vm.VideoPayload()["model"]);
        Assert.Equal("stable-audio-open", vm.MusicPayload()["model"]);
    }
}
