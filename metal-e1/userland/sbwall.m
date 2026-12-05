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

typedef struct { double x; double y; } SBPoint;
typedef struct { double width; double height; } SBSize;
typedef struct { SBPoint origin; SBSize size; } SBRect;

static const NSInteger kSBWallTag = 0x5342574C; /* 'SBWL' */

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
    Class UIImageCls = objc_getClass("UIImage");
    Class UIImageViewCls = objc_getClass("UIImageView");
    if (UIImageCls && UIImageViewCls) {
        id img = ((id (*)(id, SEL, id))objc_msgSend)(
            (id)UIImageCls, sel_registerName("imageWithContentsOfFile:"), @"/redwood/wallpaper.png");
        if (img) {
            id iv = ((id (*)(id, SEL, SBRect))objc_msgSend)(
                sb_msg0((id)UIImageViewCls, "alloc"), sel_registerName("initWithFrame:"), bounds);
            if (iv) {
                ((void (*)(id, SEL, id))objc_msgSend)(iv, sel_registerName("setImage:"), img);
                ((void (*)(id, SEL, NSInteger))objc_msgSend)(iv, sel_registerName("setContentMode:"), 2 /* ScaleAspectFill */);
                ((void (*)(id, SEL, BOOL))objc_msgSend)(iv, sel_registerName("setClipsToBounds:"), YES);
                ((void (*)(id, SEL, NSInteger))objc_msgSend)(iv, sel_registerName("setTag:"), kSBWallTag);
                ((void (*)(id, SEL, BOOL))objc_msgSend)(iv, sel_registerName("setUserInteractionEnabled:"), NO);
                ((void (*)(id, SEL, NSUInteger))objc_msgSend)(iv, sel_registerName("setAutoresizingMask:"), 18);
                return iv;
            }
        }
    }

    Class UIViewCls = objc_getClass("UIView");
    if (!UIViewCls) return nil;
    id v = ((id (*)(id, SEL, SBRect))objc_msgSend)(
        sb_msg0((id)UIViewCls, "alloc"), sel_registerName("initWithFrame:"), bounds);
    if (!v) return nil;
    ((void (*)(id, SEL, NSInteger))objc_msgSend)(v, sel_registerName("setTag:"), kSBWallTag);
    ((void (*)(id, SEL, BOOL))objc_msgSend)(v, sel_registerName("setUserInteractionEnabled:"), NO);
    ((void (*)(id, SEL, NSUInteger))objc_msgSend)(v, sel_registerName("setAutoresizingMask:"), 18);
    id bg = sb_color(0.08, 0.24, 0.50, 1.0);
    if (bg) {
        ((void (*)(id, SEL, id))objc_msgSend)(v, sel_registerName("setBackgroundColor:"), bg);
    }
    return v;
}

static void sbwall_try_install(void) {
    @autoreleasepool {
        @try {
            Class UIAppCls = objc_getClass("UIApplication");
            if (!UIAppCls) return;
            id app = sb_msg0((id)UIAppCls, "sharedApplication");
            if (!app) return;

            NSMutableArray *all = [NSMutableArray array];
            SEL scenesSel = sel_registerName("connectedScenes");
            if ([app respondsToSelector:scenesSel]) {
                id scenes = sb_msg0(app, "connectedScenes");
                SEL winSel = sel_registerName("windows");
                for (id s in scenes) {
                    if ([s respondsToSelector:winSel]) {
                        NSArray *ws = sb_msg0(s, "windows");
                        if (ws.count) [all addObjectsFromArray:ws];
                    }
                }
            }
            if (all.count == 0 && [app respondsToSelector:sel_registerName("windows")]) {
                NSArray *ws = sb_msg0(app, "windows");
                if (ws.count) [all addObjectsFromArray:ws];
            }
            if (all.count == 0) return;

            id target = nil;
            double bestLevel = 1e9;
            for (id w in all) {
                NSString *cls = NSStringFromClass([w class]);
                if ([cls rangeOfString:@"Wallpaper" options:NSCaseInsensitiveSearch].location != NSNotFound) {
                    target = w;
                    break;
                }
            }
            if (!target) {
                for (id w in all) {
                    BOOL hidden = ((BOOL (*)(id, SEL))objc_msgSend)(w, sel_registerName("isHidden"));
                    SBRect b = sb_bounds(w);
                    double lvl = ((double (*)(id, SEL))objc_msgSend)(w, sel_registerName("windowLevel"));
                    if (!hidden && b.size.width >= 300.0 && b.size.height >= 500.0 && lvl < bestLevel) {
                        bestLevel = lvl;
                        target = w;
                    }
                }
            }
            if (!target) return;

            id host = target;
            if ([target respondsToSelector:sel_registerName("rootViewController")]) {
                id rvc = sb_msg0(target, "rootViewController");
                if (rvc && [rvc respondsToSelector:sel_registerName("view")]) {
                    id rv = sb_msg0(rvc, "view");
                    if (rv) host = rv;
                }
            }

            id existing = ((id (*)(id, SEL, NSInteger))objc_msgSend)(
                host, sel_registerName("viewWithTag:"), kSBWallTag);
            if (existing) {
                ((void (*)(id, SEL, id))objc_msgSend)(host, sel_registerName("sendSubviewToBack:"), existing);
                return;
            }

            SBRect b = sb_bounds(host);
            if (b.size.width < 100.0 || b.size.height < 100.0) return;
            id wall = sb_make_view(b);
            if (!wall) return;
            ((void (*)(id, SEL, id, NSInteger))objc_msgSend)(
                host, sel_registerName("insertSubview:atIndex:"), wall, 0);
            ((void (*)(id, SEL, BOOL))objc_msgSend)(target, sel_registerName("setHidden:"), NO);
            fprintf(stderr, "sbwall: installed in %s/%s (%.0fx%.0f)\n",
                    [NSStringFromClass([target class]) UTF8String],
                    [NSStringFromClass([host class]) UTF8String],
                    b.size.width, b.size.height);
        } @catch (NSException *ex) {
            fprintf(stderr, "sbwall: caught exception %s: %s\n",
                    ex.name ? [ex.name UTF8String] : "?",
                    ex.reason ? [ex.reason UTF8String] : "?");
        }
    }
}

__attribute__((constructor))
static void sbwall_init(void) {
    const char *prog = getprogname();
    if (!prog || strcmp(prog, "SpringBoard") != 0) return;
    fprintf(stderr, "sbwall: loaded in SpringBoard (arm64e, safe)\n");

    dispatch_source_t timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, dispatch_get_main_queue());
    if (!timer) return;
    dispatch_source_set_timer(timer,
        dispatch_time(DISPATCH_TIME_NOW, (int64_t)(12 * NSEC_PER_SEC)),
        (uint64_t)(5 * NSEC_PER_SEC),
        (uint64_t)(1 * NSEC_PER_SEC));
    dispatch_source_set_event_handler(timer, ^{
        sbwall_try_install();
    });
    dispatch_resume(timer);
    static dispatch_source_t gKeepTimer;
    gKeepTimer = timer;
}
