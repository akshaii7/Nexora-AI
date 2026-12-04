import streamlit as st
import streamlit.components.v1 as components


def inject_glass_auth_theme():

    # Animated background

    wave_js = """
    <script>

    (() => {

        const parentWin = window.parent;
        const parentDoc = parentWin.document;

        if (parentDoc.getElementById('nexora-auth-wave')) {
            return;
        }

        const canvas = parentDoc.createElement('canvas');

        canvas.id = 'nexora-auth-wave';

        Object.assign(canvas.style, {
            position: 'fixed',
            inset: '0',
            width: '100vw',
            height: '100vh',
            zIndex: '0',
            pointerEvents: 'none',
            background: '#06070c'
        });

        parentDoc.body.prepend(canvas);

        const ctx = canvas.getContext('2d');

        let width;
        let height;
        let phase = 0;
        let animationId;
        let lastFrame = 0;
        let stopped = false;

        const frameInterval = 1000 / 30;

        function resize() {

            width = canvas.width = parentWin.innerWidth;
            height = canvas.height = parentWin.innerHeight;

        }

        parentWin.addEventListener('resize', resize);

        resize();

        function cleanup() {

            stopped = true;

            parentWin.cancelAnimationFrame(animationId);

            parentWin.removeEventListener('resize', resize);

            canvas.remove();

        }

        function draw(timestamp) {

            if (stopped) {
                return;
            }

            // Stop animation after leaving authentication page

            if (
                !window.frameElement ||
                !window.frameElement.isConnected ||
                !canvas.isConnected
            ) {

                cleanup();
                return;

            }

            animationId = parentWin.requestAnimationFrame(draw);

            if (parentDoc.hidden) {
                return;
            }

            const elapsed = timestamp - lastFrame;

            if (elapsed < frameInterval) {
                return;
            }

            lastFrame = timestamp - (elapsed % frameInterval);

            ctx.fillStyle = '#06070c';

            ctx.fillRect(0, 0, width, height);

            const strands = 28;

            const startX = width * 0.02;
            const endX = width * 0.98;
            const spanX = endX - startX;
            const baseY = height * 0.54;

            for (let i = 0; i < strands; i++) {

                const u = (i / (strands - 1)) * 2 - 1;

                const normIdx = i / (strands - 1);

                ctx.beginPath();

                const grad = ctx.createLinearGradient(
                    startX,
                    baseY,
                    endX,
                    baseY
                );

                const fade =
                    0.24 + (1 - Math.abs(u) * 0.52) * 0.54;

                grad.addColorStop(
                    0,
                    `rgba(108, 76, 224, ${fade * 0.65})`
                );

                grad.addColorStop(
                    0.5,
                    `rgba(156, 124, 255, ${fade * 0.95})`
                );

                grad.addColorStop(
                    1,
                    `rgba(59, 130, 246, ${fade * 0.45})`
                );

                ctx.strokeStyle = grad;
                ctx.lineWidth = 1.2;

                for (let s = 0; s <= 100; s++) {

                    const t = s / 100;

                    const x = startX + t * spanX;

                    const leftArch =
                        -Math.sin(t * Math.PI * 1.35)
                        * (height * 0.13);

                    const rightPeak =
                        -Math.pow(
                            Math.sin(
                                Math.max(
                                    0,
                                    (t - 0.42) / 0.58
                                ) * Math.PI
                            ),
                            1.45
                        ) * (height * 0.27);

                    const flow =
                        Math.sin(
                            t * 5.0 - phase + normIdx * 0.35
                        ) * 14;

                    const spineY =
                        baseY + leftArch + rightPeak + flow;

                    const twistAngle =
                        (t - 0.47) * 3.25
                        + Math.sin(phase * 0.6) * 0.12;

                    const spread =
                        (height * 0.145)
                        * (
                            0.13
                            + 0.87 * Math.abs(
                                Math.sin(twistAngle)
                            )
                        );

                    const y =
                        spineY
                        + u * spread * Math.cos(twistAngle);

                    if (s === 0) {
                        ctx.moveTo(x, y);
                    } else {
                        ctx.lineTo(x, y);
                    }

                }

                ctx.stroke();

            }

            phase += 0.028;

        }

        window.addEventListener(
            'pagehide',
            cleanup,
            { once: true }
        );

        animationId = parentWin.requestAnimationFrame(draw);

    })();

    </script>
    """

    components.html(
        wave_js,
        height=0,
        width=0
    )

    # Glassmorphism and smooth UI animations

    st.markdown("""
<style>

    #MainMenu,
    header,
    footer,
    [data-testid="stToolbar"],
    [data-testid="stSidebar"] {

        display: none !important;

    }

    .stApp,
    [data-testid="stAppViewContainer"] {

        background: transparent !important;

    }

    /* AUTH CONTAINER */

    [data-testid="stMainBlockContainer"],
    .main .block-container {

        max-width: 390px !important;
        width: 92% !important;

        margin: 0 auto !important;

        padding-top: 11vh !important;
        padding-bottom: 4vh !important;

        padding-left: 0 !important;
        padding-right: 0 !important;

        position: relative;
        z-index: 10;

        animation: authEntrance 0.35s
            cubic-bezier(0.22, 1, 0.36, 1) both;

    }

    @keyframes authEntrance {

        from {

            opacity: 0;
            transform: translateY(8px);

        }

        to {

            opacity: 1;
            transform: translateY(0);

        }

    }

    /* GLASS FORM */

    div[data-testid="stForm"] {

        background: rgba(16, 18, 28, 0.72) !important;

        backdrop-filter: blur(18px) saturate(160%) !important;

        -webkit-backdrop-filter:
            blur(18px) saturate(160%) !important;

        border: 1px solid
            rgba(255, 255, 255, 0.12) !important;

        border-radius: 22px !important;

        padding: 26px 24px !important;

        box-shadow:
            0 24px 60px rgba(0, 0, 0, 0.82),
            inset 0 1px 0 rgba(255, 255, 255, 0.1)
            !important;

        transition:
            border-color 0.25s ease,
            box-shadow 0.25s ease;

    }

    div[data-testid="stForm"]:hover {

        border-color:
            rgba(139, 92, 246, 0.42) !important;

        box-shadow:
            -10px 0 26px -10px rgba(249, 115, 22, 0.28),
            10px 0 26px -10px rgba(59, 130, 246, 0.32),
            0 24px 60px rgba(0, 0, 0, 0.85)
            !important;

    }

    /* INPUT FIELDS */

    div[data-testid="stForm"] input {

        background:
            rgba(255, 255, 255, 0.05) !important;

        border: 1px solid
            rgba(255, 255, 255, 0.11) !important;

        border-radius: 12px !important;

        color: #ffffff !important;

        padding: 9px 13px !important;

        font-size: 14px !important;

        transition:
            border-color 0.2s ease,
            box-shadow 0.2s ease;

    }

    div[data-testid="stForm"] input:focus {

        border-color: #8b5cf6 !important;

        box-shadow:
            0 0 0 2px rgba(139, 92, 246, 0.22)
            !important;

    }

    /* SIGN IN BUTTON */

    div[data-testid="stFormSubmitButton"] button {

        width: 100% !important;

        background: linear-gradient(
            135deg,
            #ec4899 0%,
            #8b5cf6 52%,
            #3b82f6 100%
        ) !important;

        color: #ffffff !important;

        border: none !important;

        border-radius: 999px !important;

        padding: 9px 18px !important;

        font-size: 14px !important;
        font-weight: 600 !important;

        margin-top: 6px !important;

        transition:
            transform 0.15s ease,
            box-shadow 0.2s ease,
            filter 0.2s ease;

    }

    div[data-testid="stFormSubmitButton"] button:hover {

        transform: translateY(-1px);

        filter: brightness(1.08);

        box-shadow:
            0 5px 22px rgba(139, 92, 246, 0.35);

    }

    div[data-testid="stFormSubmitButton"] button:active {

        transform: scale(0.97);

    }

    /* SECONDARY BUTTONS */

    .stButton button {

        background:
            rgba(255, 255, 255, 0.06) !important;

        backdrop-filter: blur(12px) !important;

        border: 1px solid
            rgba(255, 255, 255, 0.1) !important;

        color: #cbd5e1 !important;

        border-radius: 999px !important;

        font-size: 13px !important;

        padding: 6px 16px !important;

        transition:
            background 0.2s ease,
            transform 0.15s ease,
            color 0.2s ease;

    }

    .stButton button:hover {

        background:
            rgba(255, 255, 255, 0.11) !important;

        color: #ffffff !important;

    }

    .stButton button:active {

        transform: scale(0.98);

    }

    /* SIGNING IN SPINNER */

    [data-testid="stSpinner"] {

        color: #a78bfa !important;

    }

    /* ACCESSIBILITY */

    @media (prefers-reduced-motion: reduce) {

        *, *::before, *::after {

            animation: none !important;
            transition: none !important;

        }

        #nexora-auth-wave {

            display: none !important;

        }

    }

</style>
    """, unsafe_allow_html=True)