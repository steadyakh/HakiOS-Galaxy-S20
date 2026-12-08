/*
 * sbwall.m: Safe native arm64e wallpaper stand-in for SpringBoard on iOS 27.
 * Pure ObjC runtime + ARC, wrapped in @try/@catch, loads /redwood/wallpaper.png
 * via UIImageView (with deep-blue UIColor fallback). Zero CGColorRef/CoreGraphics.
 */
#import <Foundation/Foundation.h>
#import <objc/runtime.h>
#import <objc/message.h>
#include <stdio.h>
#include <string.h>
#include <dlfcn.h>
#include <unistd.h>
#include <time.h>
#include <sys/sysctl.h>

#if defined(X1S_NATIVE_WALLPAPER)
static const double kDefaultBackdropScale = 0.25;
#else
static const double kDefaultBackdropScale = 0.125;

typedef struct { double x; double y; } SBPoint;
typedef struct { double width; double height; } SBSize;
typedef struct { SBPoint origin; SBSize size; } SBRect;

static const NSInteger kSBWallTag = 0x5342574C; /* 'SBWL' */
static const NSInteger kSBFpsTag  = 0x53465053; /* 'SFPS' */

static id sb_msg0(id obj, const char *sel);
static SBRect sb_bounds(id obj);
static id sb_color(double r, double g, double b, double a);

@interface SBFpsHelper : NSObject
@property (nonatomic, strong) id label;
@property (nonatomic, assign) int frames;
@property (nonatomic, assign) double lastTs;
- (void)tick:(id)link;
@end

@implementation SBFpsHelper
- (void)tick:(id)link {
    (void)link;
    @try {
        struct timespec ts;
        clock_gettime(CLOCK_MONOTONIC, &ts);
        double now = (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
        self.frames++;
        if (self.lastTs <= 0.0) {
            self.lastTs = now;
            return;
        }
        double dt = now - self.lastTs;
        if (dt >= 0.5 && self.label) {
            int fps = (int)((double)self.frames / dt + 0.5);
            self.frames = 0;
            self.lastTs = now;
            NSString *txt = [NSString stringWithFormat:@"%d FPS", fps];
            ((void (*)(id, SEL, id))objc_msgSend)(self.label, sel_registerName("setText:"), txt);
            id col = (fps >= 45) ? sb_color(0.2, 1.0, 0.3, 1.0)
                   : (fps >= 25) ? sb_color(1.0, 0.85, 0.1, 1.0)
                                 : sb_color(1.0, 0.25, 0.25, 1.0);
            if (col) {
                ((void (*)(id, SEL, id))objc_msgSend)(self.label, sel_registerName("setTextColor:"), col);
            }
        }
    } @catch (NSException *ex) { (void)ex; }
}
@end

static SBFpsHelper *gFpsHelper;
static id gFpsLink;

static void sbfps_try_install(void) {
    @autoreleasepool {
        @try {
            if (gFpsHelper && gFpsHelper.label) {
                id sv = sb_msg0(gFpsHelper.label, "superview");
                if (sv) {
                    ((void (*)(id, SEL, id))objc_msgSend)(sv, sel_registerName("bringSubviewToFront:"), gFpsHelper.label);
                    return;
                }
            }
            Class UIAppCls = objc_getClass("UIApplication");
            Class UILabelCls = objc_getClass("UILabel");
            Class UIFontCls = objc_getClass("UIFont");
            Class CADispCls = objc_getClass("CADisplayLink");
            if (!UIAppCls || !UILabelCls || !CADispCls) return;
            id app = sb_msg0((id)UIAppCls, "sharedApplication");
            if (!app) return;

            NSMutableArray *all = [NSMutableArray array];
            if ([app respondsToSelector:sel_registerName("connectedScenes")]) {
                for (id s in sb_msg0(app, "connectedScenes")) {
                    if ([s respondsToSelector:sel_registerName("windows")]) {
                        NSArray *ws = sb_msg0(s, "windows");
                        if (ws.count) [all addObjectsFromArray:ws];
                    }
                }
            }
            if (all.count == 0 && [app respondsToSelector:sel_registerName("windows")]) {
                NSArray *ws = sb_msg0(app, "windows");
                if (ws.count) [all addObjectsFromArray:ws];
            }
            id target = nil;
            double bestLevel = -1e9;
            for (id w in all) {
                NSString *cls = NSStringFromClass([w class]);
                if ([cls rangeOfString:@"Wallpaper" options:NSCaseInsensitiveSearch].location != NSNotFound) continue;
                BOOL hidden = ((BOOL (*)(id, SEL))objc_msgSend)(w, sel_registerName("isHidden"));
                SBRect b = sb_bounds(w);
                double lvl = ((double (*)(id, SEL))objc_msgSend)(w, sel_registerName("windowLevel"));
                if (!hidden && b.size.width >= 300.0 && b.size.height >= 500.0 && lvl >= bestLevel) {
                    bestLevel = lvl;
                    target = w;
                }
            }
            if (!target) return;

            id existing = ((id (*)(id, SEL, NSInteger))objc_msgSend)(target, sel_registerName("viewWithTag:"), kSBFpsTag);
            if (existing) return;

            SBRect frame = { { 12.0, 48.0 }, { 70.0, 22.0 } };
            id lbl = ((id (*)(id, SEL, SBRect))objc_msgSend)(
                sb_msg0((id)UILabelCls, "alloc"), sel_registerName("initWithFrame:"), frame);
            if (!lbl) return;
            ((void (*)(id, SEL, NSInteger))objc_msgSend)(lbl, sel_registerName("setTag:"), kSBFpsTag);
            ((void (*)(id, SEL, BOOL))objc_msgSend)(lbl, sel_registerName("setUserInteractionEnabled:"), NO);
            ((void (*)(id, SEL, id))objc_msgSend)(lbl, sel_registerName("setText:"), @"-- FPS");
            ((void (*)(id, SEL, NSInteger))objc_msgSend)(lbl, sel_registerName("setTextAlignment:"), 1 /* Center */);
            id bg = sb_color(0.0, 0.0, 0.0, 0.65);
            if (bg) ((void (*)(id, SEL, id))objc_msgSend)(lbl, sel_registerName("setBackgroundColor:"), bg);
            id fg = sb_color(0.2, 1.0, 0.3, 1.0);
            if (fg) ((void (*)(id, SEL, id))objc_msgSend)(lbl, sel_registerName("setTextColor:"), fg);
            if (UIFontCls) {
                id fnt = ((id (*)(id, SEL, double))objc_msgSend)((id)UIFontCls, sel_registerName("boldSystemFontOfSize:"), 12.0);
                if (fnt) ((void (*)(id, SEL, id))objc_msgSend)(lbl, sel_registerName("setFont:"), fnt);
            }
            ((void (*)(id, SEL, id))objc_msgSend)(target, sel_registerName("addSubview:"), lbl);

            if (!gFpsHelper) gFpsHelper = [[SBFpsHelper alloc] init];
            gFpsHelper.label = lbl;
            if (!gFpsLink) {
                gFpsLink = ((id (*)(id, SEL, id, SEL))objc_msgSend)(
                    (id)CADispCls, sel_registerName("displayLinkWithTarget:selector:"),
                    gFpsHelper, sel_registerName("tick:"));
                if (gFpsLink) {
                    ((void (*)(id, SEL, id, id))objc_msgSend)(
                        gFpsLink, sel_registerName("addToRunLoop:forMode:"),
                        [NSRunLoop mainRunLoop], NSRunLoopCommonModes);
                }
            }
            fprintf(stderr, "x1s-ul: sbfps: installed FPS overlay on %s\n",
                    [NSStringFromClass([target class]) UTF8String]);
        } @catch (NSException *ex) {
            fprintf(stderr, "x1s-ul: sbfps: caught %s\n", ex.name ? [ex.name UTF8String] : "?");
        }
    }
}

static id sb_msg0(id obj, const char *sel) {
    return ((id (*)(id, SEL))objc_msgSend)(obj, sel_registerName(sel));
}

static SBRect sb_bounds(id obj) {
    return ((SBRect (*)(id, SEL))objc_msgSend)(obj, sel_registerName("bounds"));
}

static id sb_color(double r, double g, double b, double a) {
    Class cls = objc_getClass("UIColor");
    if (!cls) return nil;
    return ((id (*)(id, SEL, double, double, double, double))objc_msgSend)(
        (id)cls, sel_registerName("colorWithRed:green:blue:alpha:"), r, g, b, a);
}

static id sb_make_view(SBRect bounds) {
    /* x1s 6 Dec: use a lightweight, zero-texture CAGradientLayer wallpaper instead of decoding a
     * huge 18 MB wallpaper.png (which triggered t283-t286 freezes). Draws in <0.1 ms with 0 MB texture RAM. */
    Class UIViewCls = objc_getClass("UIView");
    if (!UIViewCls) return nil;
    id v = ((id (*)(id, SEL, SBRect))objc_msgSend)(
        sb_msg0((id)UIViewCls, "alloc"), sel_registerName("initWithFrame:"), bounds);
    if (!v) return nil;
    ((void (*)(id, SEL, NSInteger))objc_msgSend)(v, sel_registerName("setTag:"), kSBWallTag);
    ((void (*)(id, SEL, BOOL))objc_msgSend)(v, sel_registerName("setUserInteractionEnabled:"), NO);
    ((void (*)(id, SEL, NSUInteger))objc_msgSend)(v, sel_registerName("setAutoresizingMask:"), 18);
    id bg = sb_color(0.06, 0.14, 0.34, 1.0);
    if (bg) {
        ((void (*)(id, SEL, id))objc_msgSend)(v, sel_registerName("setBackgroundColor:"), bg);
    }
    Class GradCls = objc_getClass("CAGradientLayer");
    if (GradCls) {
        id grad = sb_msg0((id)GradCls, "layer");
        id layer = sb_msg0(v, "layer");
        if (grad && layer) {
            ((void (*)(id, SEL, SBRect))objc_msgSend)(grad, sel_registerName("setFrame:"), bounds);
            id c1 = sb_color(0.05, 0.11, 0.28, 1.0);
            id c2 = sb_color(0.11, 0.28, 0.58, 1.0);
            id c3 = sb_color(0.16, 0.48, 0.66, 1.0);
            id cg1 = c1 ? sb_msg0(c1, "CGColor") : nil;
            id cg2 = c2 ? sb_msg0(c2, "CGColor") : nil;
            id cg3 = c3 ? sb_msg0(c3, "CGColor") : nil;
            if (cg1 && cg2 && cg3) {
                NSArray *colors = @[ cg1, cg2, cg3 ];
                ((void (*)(id, SEL, id))objc_msgSend)(grad, sel_registerName("setColors:"), colors);
                ((void (*)(id, SEL, id, unsigned int))objc_msgSend)(
                    layer, sel_registerName("insertSublayer:atIndex:"), grad, 0);
            }
        }
    }
    return v;
}

static void sbwall_try_install(void) {
    /* Keep screen awake so idle auto-blank doesn't dim/freeze the display.
     * Note: do NOT mutate _SBWallpaperSecureWindow or hide PosterBoard subviews (caused 1-2 s
     * kernel/GPU freeze in t283-t286 and t308). Real wallpaper requires PosterBoard PNG overlay. */
    @autoreleasepool {
        @try {
            Class UIAppCls = objc_getClass("UIApplication");
            if (!UIAppCls) return;
            id app = sb_msg0((id)UIAppCls, "sharedApplication");
            if (!app) return;
            if ([app respondsToSelector:sel_registerName("setIdleTimerDisabled:")]) {
                ((void (*)(id, SEL, BOOL))objc_msgSend)(app, sel_registerName("setIdleTimerDisabled:"), YES);
            }
        } @catch (NSException *ex) { (void)ex; }
    }
}

#endif

/*
 * Speed (6 Dec, from the A21s iOS 27 port, which runs Liquid Glass at up to 60 fps on a Mali-G52):
 * iOS 27's glass is drawn by one shader of ~23,700 instructions over every backdrop pixel; t258 measured
 * 42 s to compile it and 136-481 ms per frame. Two cures, both in every process this library is put in:
 *   1. Reduce Transparency switched on at run time (_AXSSetEnhanceBackgroundContrastEnabled), again after 3 s,
 *      as a plist key alone did not take (t268 still drew the glass shader);
 *   2. CABackdropLayer's scale (the resolution the backdrop is blurred at) at most 0.25.
 * /private/var/local/backdrop-scale (a number between 0 and 1) changes the cap; 1 turns the cap off.
 */
static double gBDMax;
static double (*gBDScale)(id, SEL);
static void (*gBDSetScale)(id, SEL, double);

static double sb_bd_scale(id self, SEL _cmd) {
    double s = gBDScale ? gBDScale(self, _cmd) : gBDMax;
    return (s <= 0.0 || s > gBDMax) ? gBDMax : s;
}

static void sb_bd_set_scale(id self, SEL _cmd, double s) {
    if (s > gBDMax) s = gBDMax;
    if (gBDSetScale) gBDSetScale(self, _cmd, s);
}

#if !defined(X1S_NATIVE_WALLPAPER) || defined(X1S_REDUCE_GLASS)
static void sb_reduce_transparency(void) {
    void *ah = dlopen("/usr/lib/libAccessibility.dylib", RTLD_LAZY);
    void (*set)(unsigned char) = (void (*)(unsigned char))dlsym(ah ? ah : RTLD_DEFAULT, "_AXSSetEnhanceBackgroundContrastEnabled");
    unsigned char (*get)(void) = (unsigned char (*)(void))dlsym(ah ? ah : RTLD_DEFAULT, "_AXSEnhanceBackgroundContrastEnabled");
    int before = get ? (int)get() : -1;
    if (set) set(1);
    fprintf(stderr, "x1s-ul: %s: Reduce Transparency %d -> %d (setter %s)\n", getprogname(), before,
            get ? (int)get() : -1, set ? "found" : "MISSING");
}
#endif

static void sb_clamp_backdrops(void) {
    double want = kDefaultBackdropScale;
    FILE *f = fopen("/private/var/local/backdrop-scale", "r");
    if (f) {
        double v = 0;
        if (fscanf(f, "%lf", &v) == 1) want = v;
        fclose(f);
    }
    if (want <= 0.0 || want >= 1.0) {
        fprintf(stderr, "x1s-ul: %s: backdrop scale not capped (%.2f)\n", getprogname(), want);
        return;
    }
    Class cls = objc_getClass("CABackdropLayer");
    if (!cls) {
        fprintf(stderr, "x1s-ul: %s: no CABackdropLayer class\n", getprogname());
        return;
    }
    gBDMax = want;
    Method g = class_getInstanceMethod(cls, sel_registerName("scale"));
    Method s = class_getInstanceMethod(cls, sel_registerName("setScale:"));
    if (g) gBDScale = (double (*)(id, SEL))method_setImplementation(g, (IMP)sb_bd_scale);
    if (s) gBDSetScale = (void (*)(id, SEL, double))method_setImplementation(s, (IMP)sb_bd_set_scale);
    fprintf(stderr, "x1s-ul: %s: CABackdropLayer scale capped at %.2f (getter %d, setter %d)\n", getprogname(),
            gBDMax, g != NULL, s != NULL);
}

/*
 * OneiOS DisplayLinks + SnapshotFormat (ported 6 Dec):
 *   1. DisplayLinks: iOS 27's AnimationKit InProcessAnimationManager asks CADisplayLink for 20..120,
 *      30 preferred (33 ms choppy frames on swipes & scrolling in Settings/apps). Raising those links
 *      to CAFrameRateRangeDefault {0,0,0} runs swipes & scrolling at full 60 Hz! Idle 10/15 Hz links
 *      stay untouched.
 *   2. SnapshotFormat: +[XBApplicationSnapshotManifestImpl _outputFormatForSnapshot:] forces JPEG(3)
 *      or PNG(0) instead of ATX (CPU ASTC compression, which freezes SpringBoard/apps for seconds).
 */
typedef struct { float minimum, maximum, preferred; } SBRateRange;
static id (*gDL_made)(id, SEL, id, SEL);
static id (*gDL_withDisp)(id, SEL, id, id, SEL);
static id (*gDL_screenMade)(id, SEL, id, SEL);
static void (*gDL_setFps)(id, SEL, long);
static void (*gDL_setRange)(id, SEL, SBRateRange);
static char gDL_fullKey, gDL_classKey;
static int gDL_said = 0;

static id sb_dl_mark(id link, id target) {
    if (!link || !target) return link;
    Class cls = object_getClass(target);
    objc_setAssociatedObject(link, &gDL_classKey, (id)cls, OBJC_ASSOCIATION_ASSIGN);
    const char *name = class_getName(cls);
    if (name && strstr(name, "InProcessAnimationManager")) {
        objc_setAssociatedObject(link, &gDL_fullKey, @YES, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    return link;
}

static BOOL sb_dl_is_full(id link) {
    return link && objc_getAssociatedObject(link, &gDL_fullKey) != nil;
}

static BOOL sb_dl_preexisting_anim(id link, SBRateRange asked) {
    if (!link || objc_getAssociatedObject(link, &gDL_classKey) != nil) return NO;
    return asked.maximum >= 60.0f && asked.minimum >= 20.0f && asked.preferred >= 30.0f && asked.preferred < 120.0f;
}

static id sb_dl_made(id self, SEL _cmd, id target, SEL action) {
    return sb_dl_mark(gDL_made(self, _cmd, target, action), target);
}
static id sb_dl_withDisp(id self, SEL _cmd, id disp, id target, SEL action) {
    return sb_dl_mark(gDL_withDisp(self, _cmd, disp, target, action), target);
}
static id sb_dl_screenMade(id self, SEL _cmd, id target, SEL action) {
    return sb_dl_mark(gDL_screenMade(self, _cmd, target, action), target);
}

static void sb_dl_setFps(id self, SEL _cmd, long asked) {
    if (sb_dl_is_full(self)) {
        if (!gDL_said) {
            gDL_said = 1;
            fprintf(stderr, "x1s-ul: %s: DisplayLinks raised in-process animation fps %ld -> panel rate\n",
                    getprogname(), asked);
        }
        asked = 0;
    }
    gDL_setFps(self, _cmd, asked);
}

static void sb_dl_setRange(id self, SEL _cmd, SBRateRange asked) {
    if (sb_dl_is_full(self) || sb_dl_preexisting_anim(self, asked)) {
        if (!gDL_said) {
            gDL_said = 1;
            fprintf(stderr, "x1s-ul: %s: DisplayLinks raised animation range %.0f..%.0f (pref %.0f) -> panel rate\n",
                    getprogname(), asked.minimum, asked.maximum, asked.preferred);
        }
        asked.minimum = 0.0f;
        asked.maximum = 0.0f;
        asked.preferred = 0.0f;
    }
    gDL_setRange(self, _cmd, asked);
}

static void sb_hook_display_links(void) {
    Class link = objc_getClass("CADisplayLink");
    if (!link) return;
    Method f = class_getInstanceMethod(link, sel_registerName("setPreferredFramesPerSecond:"));
    Method r = class_getInstanceMethod(link, sel_registerName("setPreferredFrameRateRange:"));
    Method m = class_getClassMethod(link, sel_registerName("displayLinkWithTarget:selector:"));
    Method d = class_getClassMethod(link, sel_registerName("displayLinkWithDisplay:target:selector:"));
    Class disp = objc_getClass("CADisplay");
    Method s = disp ? class_getInstanceMethod(disp, sel_registerName("displayLinkWithTarget:selector:")) : NULL;
    int makers = (m != NULL) + (d != NULL) + (s != NULL);
    if (!f || !r || !makers) return;
    gDL_setFps = (void (*)(id, SEL, long))method_setImplementation(f, (IMP)sb_dl_setFps);
    gDL_setRange = (void (*)(id, SEL, SBRateRange))method_setImplementation(r, (IMP)sb_dl_setRange);
    if (m) gDL_made = (id (*)(id, SEL, id, SEL))method_setImplementation(m, (IMP)sb_dl_made);
    if (d) gDL_withDisp = (id (*)(id, SEL, id, id, SEL))method_setImplementation(d, (IMP)sb_dl_withDisp);
    if (s) gDL_screenMade = (id (*)(id, SEL, id, SEL))method_setImplementation(s, (IMP)sb_dl_screenMade);
    fprintf(stderr, "x1s-ul: %s: DisplayLinks hooked (%d makers)\n", getprogname(), makers);
}

static long sb_snapshot_format(id self, SEL _cmd, id snapshot) {
    (void)self; (void)_cmd;
    SEL opaque = sel_registerName("isImageOpaque");
    if (snapshot && class_getInstanceMethod(object_getClass(snapshot), opaque) &&
        ((BOOL (*)(id, SEL))objc_msgSend)(snapshot, opaque)) {
        return 3; /* JPEG */
    }
    return 0; /* PNG */
}

static void sb_hook_snapshots(void) {
    static BOOL done = NO;
    if (done) return;
    Class manifest = objc_getClass("XBApplicationSnapshotManifestImpl");
    Method m = manifest ? class_getClassMethod(manifest, sel_registerName("_outputFormatForSnapshot:")) : NULL;
    if (!m) return;
    method_setImplementation(m, (IMP)sb_snapshot_format);
    done = YES;
    fprintf(stderr, "x1s-ul: %s: Snapshots hooked (JPEG/PNG, no CPU ATX)\n", getprogname());
}

__attribute__((constructor))
static void sbspeed_init(void) {
    @autoreleasepool {
        @try {
            sb_clamp_backdrops();
            sb_hook_display_links();
            sb_hook_snapshots();
#if defined(X1S_NATIVE_WALLPAPER)
            if (strcmp(getprogname(), "SpringBoard") == 0) {
                NSString *collections = @"/Library/Wallpaper/Collections";
                NSString *d73 = [collections stringByAppendingPathComponent:
                    @"iPhone-D73-D74.wallpaperCollection/Wallpapers/7600.Space_Black-D73.wallpaper/"
                    @"7600.DK_Background-393w-852h@3x~iphone.ca/assets/Background.png"];
                NSString *generic = [collections stringByAppendingPathComponent:
                    @"iOS_17~iphone.wallpaperCollection/Wallpapers/7565.iOS_17-393w-852h@3x~iphone.wallpaper/"
                    @"7565.iOS_17_Background-393w-852h@3x~iphone.ca/assets/Background Light.png"];
                NSString *x1s = [collections stringByAppendingPathComponent:
                    @"iOS_17~iphone.wallpaperCollection/Wallpapers/7565.iOS_17-375w-812h@2x~iphone.wallpaper/"
                    @"7565.iOS_17_Background-375w-812h@2x~iphone.ca/assets/Background Light.png"];
                NSFileManager *files = [NSFileManager defaultManager];
                char model[32] = "unknown";
                size_t length = sizeof(model);
                if (sysctlbyname("hw.machine", model, &length, NULL, 0) != 0) {
                    strcpy(model, "unknown");
                }
                fprintf(stderr, "x1s-ul: SpringBoard: native wallpaper model=%s generic=%d d73=%d x1s=%d\n", model,
                        [files isReadableFileAtPath:generic], [files isReadableFileAtPath:d73],
                        [files isReadableFileAtPath:x1s]);
            }
#endif
#if !defined(X1S_NATIVE_WALLPAPER) || defined(X1S_REDUCE_GLASS)
            sb_reduce_transparency();
#endif
            if (getprogname() && (strcmp(getprogname(), "SpringBoard") == 0 ||
                                  strcmp(getprogname(), "Preferences") == 0)) {
                dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 3 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{
#if !defined(X1S_NATIVE_WALLPAPER) || defined(X1S_REDUCE_GLASS)
                    sb_reduce_transparency();
#endif
                    sb_hook_snapshots();
                });
            }
        } @catch (NSException *ex) {
            fprintf(stderr, "x1s-ul: speed setup caught %s\n", ex.name ? [ex.name UTF8String] : "?");
        }
    }
}

#if !defined(X1S_NATIVE_WALLPAPER)
__attribute__((constructor))
static void sbwall_init(void) {
    const char *prog = getprogname();
    if (!prog || strcmp(prog, "SpringBoard") != 0) return;
    fprintf(stderr, "x1s-ul: sbwall: loaded in SpringBoard (arm64e, safe)\n");

    dispatch_source_t timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, dispatch_get_main_queue());
    if (!timer) return;
    dispatch_source_set_timer(timer,
        dispatch_time(DISPATCH_TIME_NOW, (int64_t)(12 * NSEC_PER_SEC)),
        (uint64_t)(5 * NSEC_PER_SEC),
        (uint64_t)(1 * NSEC_PER_SEC));
    dispatch_source_set_event_handler(timer, ^{
        sbwall_try_install();
        /* sbfps_try_install() disabled: 7/7 freezes in t305/t308-t314 happened 0.7-1.1 s after it! */
    });
    dispatch_resume(timer);
    static dispatch_source_t gKeepTimer;
    gKeepTimer = timer;
}
#endif
