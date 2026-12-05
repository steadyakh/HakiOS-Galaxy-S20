/*
 * sbwall.m: Lightweight native arm64e wallpaper stand-in for SpringBoard on iOS 27.
 * Uses pure Objective-C runtime (links ONLY Foundation + libobjc, zero UIKit/QuartzCore
 * SDK link dependencies) with ARC so it loads cleanly on iOS 27.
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
    Class UIViewCls = objc_getClass("UIView");
    Class CAGradCls = objc_getClass("CAGradientLayer");
    if (!UIViewCls) return nil;

    id v = ((id (*)(id, SEL, SBRect))objc_msgSend)(
        sb_msg0((id)UIViewCls, "alloc"), sel_registerName("initWithFrame:"), bounds);
    if (!v) return nil;

    ((void (*)(id, SEL, NSInteger))objc_msgSend)(v, sel_registerName("setTag:"), kSBWallTag);
    ((void (*)(id, SEL, BOOL))objc_msgSend)(v, sel_registerName("setUserInteractionEnabled:"), NO);
    ((void (*)(id, SEL, NSUInteger))objc_msgSend)(v, sel_registerName("setAutoresizingMask:"), 18 /* flex W|H */);

    id bg = sb_color(0.06, 0.16, 0.38, 1.0);
    if (bg) {
        ((void (*)(id, SEL, id))objc_msgSend)(v, sel_registerName("setBackgroundColor:"), bg);
    }

    if (CAGradCls) {
        id g = sb_msg0((id)CAGradCls, "layer");
        if (g) {
            ((void (*)(id, SEL, SBRect))objc_msgSend)(g, sel_registerName("setFrame:"), bounds);
            id c1 = sb_color(0.05, 0.12, 0.32, 1.0);
            id c2 = sb_color(0.08, 0.28, 0.55, 1.0);
            id c3 = sb_color(0.16, 0.46, 0.68, 1.0);
            id c4 = sb_color(0.07, 0.18, 0.38, 1.0);
            if (c1 && c2 && c3 && c4) {
                id cg1 = sb_msg0(c1, "CGColor");
                id cg2 = sb_msg0(c2, "CGColor");
                id cg3 = sb_msg0(c3, "CGColor");
                id cg4 = sb_msg0(c4, "CGColor");
                if (cg1 && cg2 && cg3 && cg4) {
                    NSArray *colors = @[cg1, cg2, cg3, cg4];
                    ((void (*)(id, SEL, id))objc_msgSend)(g, sel_registerName("setColors:"), colors);
                    ((void (*)(id, SEL, id))objc_msgSend)(g, sel_registerName("setLocations:"), @[@0.0, @0.38, @0.72, @1.0]);
                    SBPoint sp = {0.15, 0.0}, ep = {0.85, 1.0};
                    ((void (*)(id, SEL, SBPoint))objc_msgSend)(g, sel_registerName("setStartPoint:"), sp);
                    ((void (*)(id, SEL, SBPoint))objc_msgSend)(g, sel_registerName("setEndPoint:"), ep);
                    id layer = sb_msg0(v, "layer");
                    if (layer) {
                        ((void (*)(id, SEL, id, unsigned))objc_msgSend)(
                            layer, sel_registerName("insertSublayer:atIndex:"), g, 0);
                    }
                }
            }
        }
    }
    return v;
}

static void sbwall_try_install(void) {
    @autoreleasepool {
        Class UIAppCls = objc_getClass("UIApplication");
        if (!UIAppCls) return;
        id app = sb_msg0((id)UIAppCls, "sharedApplication");
        if (!app) return;

        NSMutableArray *all = [NSMutableArray array];
        SEL scenesSel = sel_registerName("connectedScenes");
        if ([app respondsToSelector:scenesSel]) {
            NSSet *scenes = sb_msg0(app, "connectedScenes");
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

        id existing = ((id (*)(id, SEL, NSInteger))objc_msgSend)(
            target, sel_registerName("viewWithTag:"), kSBWallTag);
        if (existing) {
            ((void (*)(id, SEL, id))objc_msgSend)(target, sel_registerName("sendSubviewToBack:"), existing);
            return;
        }

        SBRect b = sb_bounds(target);
        if (b.size.width < 100.0 || b.size.height < 100.0) return;
        id wall = sb_make_view(b);
        if (!wall) return;
        ((void (*)(id, SEL, id, NSInteger))objc_msgSend)(
            target, sel_registerName("insertSubview:atIndex:"), wall, 0);
        ((void (*)(id, SEL, BOOL))objc_msgSend)(target, sel_registerName("setHidden:"), NO);
        fprintf(stderr, "sbwall: installed in %s (%.0fx%.0f)\n",
                [NSStringFromClass([target class]) UTF8String], b.size.width, b.size.height);
    }
}

__attribute__((constructor))
static void sbwall_init(void) {
    const char *prog = getprogname();
    if (!prog || strcmp(prog, "SpringBoard") != 0) return;
    fprintf(stderr, "sbwall: loaded in SpringBoard (arm64e, pure runtime)\n");

    dispatch_source_t timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, dispatch_get_main_queue());
    if (!timer) return;
    dispatch_source_set_timer(timer,
        dispatch_time(DISPATCH_TIME_NOW, (int64_t)(10 * NSEC_PER_SEC)),
        (uint64_t)(4 * NSEC_PER_SEC),
        (uint64_t)(1 * NSEC_PER_SEC));
    dispatch_source_set_event_handler(timer, ^{
        sbwall_try_install();
    });
    dispatch_resume(timer);
    static dispatch_source_t gKeepTimer;
    gKeepTimer = timer;
}
