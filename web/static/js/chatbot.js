document.addEventListener("DOMContentLoaded", () => {
    const chatForm = document.getElementById("chatForm");
    const chatInput = document.getElementById("chatInput");
    const chatMessages = document.getElementById("chatMessages");
    const sendButton = document.getElementById("sendButton");

    const logoUrl = "/static/img/logo-chatbot.svg";

    function scrollToBottom() {
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }

    // Membuat avatar
    function createAvatar(sender) {
        const avatar = document.createElement("div");
        avatar.className = "message-avatar";

        if (sender === "bot") {
            const image = document.createElement("img");
            image.src = logoUrl;
            image.alt = "Logo Tanya Tiliek";
            avatar.appendChild(image);
        } else {
            avatar.textContent = "K";
        }

        return avatar;
    }

    // Membuat pesan
    function addMessage(message, sender) {
        const wrapper = document.createElement("div");
        wrapper.className = `message ${sender}-message`;

        const avatar = createAvatar(sender);

        const content = document.createElement("div");
        content.className = "message-content";

        const paragraph = document.createElement("p");
        paragraph.textContent = message;

        content.appendChild(paragraph);
        wrapper.append(avatar, content);
        chatMessages.appendChild(wrapper);

        scrollToBottom();

        return content;
    }

    // Menampilkan indikator proses
    function addLoadingMessage() {
        const wrapper = document.createElement("div");
        wrapper.className = "message bot-message loading-message";

        const avatar = createAvatar("bot");

        const content = document.createElement("div");
        content.className = "message-content";

        const paragraph = document.createElement("p");
        paragraph.textContent = "Sedang menganalisis berita...";

        content.appendChild(paragraph);
        wrapper.append(avatar, content);
        chatMessages.appendChild(wrapper);

        scrollToBottom();

        return wrapper;
    }

    // Menampilkan jawaban dengan paragraf dan daftar sederhana
    function renderResponse(content, response) {
        content.replaceChildren();

        const lines = String(response || "").split("\n");
        let currentList = null;

        lines.forEach(line => {
            const trimmed = line.trim();

            if (!trimmed) {
                currentList = null;
                return;
            }

            // Daftar dengan tanda - atau *
            if (/^[-*]\s+/.test(trimmed)) {
                if (!currentList) {
                    currentList = document.createElement("ul");
                    content.appendChild(currentList);
                }

                const item = document.createElement("li");
                item.textContent = trimmed.replace(/^[-*]\s+/, "");
                currentList.appendChild(item);
                return;
            }

            // Daftar bernomor
            if (/^\d+[.)]\s+/.test(trimmed)) {
                if (!currentList || currentList.tagName !== "OL") {
                    currentList = document.createElement("ol");
                    content.appendChild(currentList);
                }

                const item = document.createElement("li");
                item.textContent = trimmed.replace(/^\d+[.)]\s+/, "");
                currentList.appendChild(item);
                return;
            }

            currentList = null;

            const paragraph = document.createElement("p");
            paragraph.textContent = trimmed.replace(/^#{1,6}\s+/, "");
            content.appendChild(paragraph);
        });
    }

    // Menampilkan kartu berita terkait
    function addNews(content, news) {
        if (!news || news.length === 0) return;

        const section = document.createElement("div");
        section.className = "news-results";

        const heading = document.createElement("h4");
        heading.textContent = "Berita yang menjadi referensi";
        section.appendChild(heading);

        news.forEach((item, index) => {
            const card = document.createElement("article");
            card.className = "news-result";

            const number = document.createElement("span");
            number.className = "news-result-number";
            number.textContent = `BERITA ${String(index + 1).padStart(2, "0")}`;

            const title = document.createElement("h4");
            title.textContent = item.judul || "Judul tidak tersedia";

            const meta = document.createElement("p");
            meta.className = "news-result-meta";
            meta.textContent =
                `${item.sumber || "Sumber tidak diketahui"} · ${item.tanggal_terbit || "Tanggal tidak tersedia"}`;

            card.append(number, title, meta);

            if (item.topik) {
                const topic = document.createElement("p");
                topic.textContent = `Topik: ${item.topik}`;
                card.appendChild(topic);
            }

            if (item.sentimen) {
                const sentiment = document.createElement("p");
                sentiment.textContent = `Sentimen: ${item.sentimen}`;
                card.appendChild(sentiment);
            }

            if (item.ringkasan) {
                const summary = document.createElement("p");
                summary.className = "news-result-summary";
                summary.textContent = item.ringkasan;
                card.appendChild(summary);
            }

            if (item.url) {
                const link = document.createElement("a");
                link.href = item.url;
                link.target = "_blank";
                link.rel = "noopener noreferrer";
                link.textContent = "Baca berita";

                card.appendChild(link);
            }

            section.appendChild(card);
        });

        content.appendChild(section);
    }

    // Menampilkan daftar topik
    function addTopics(content, topics) {
        if (!topics || topics.length === 0) return;

        const section = document.createElement("div");
        section.className = "chat-topic-results";

        const heading = document.createElement("h4");
        heading.textContent = "Daftar topik";
        section.appendChild(heading);

        topics.forEach(item => {
            const paragraph = document.createElement("p");

            const name = item.nama_topik || "Topik";
            const count = item.jumlah_berita ?? item.jumlah ?? 0;

            paragraph.textContent = `${name}: ${count} berita`;
            section.appendChild(paragraph);
        });

        content.appendChild(section);
    }

    // Mengirim pesan ke Flask
    async function sendMessage(message) {
        const cleanMessage = message.trim();

        if (!cleanMessage || sendButton.disabled) return;

        addMessage(cleanMessage, "user");

        chatInput.value = "";
        sendButton.disabled = true;
        sendButton.textContent = "...";

        const loading = addLoadingMessage();

        try {
            const response = await fetch("/api/chatbot", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    message: cleanMessage
                })
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(
                    data.response || "Gagal menghubungi server."
                );
            }

            const content = loading.querySelector(".message-content");

            loading.classList.remove("loading-message");

            renderResponse(content, data.response);

            addNews(content, data.news);
            addTopics(content, data.topics);

        } catch (error) {
            const content = loading.querySelector(".message-content");

            loading.classList.remove("loading-message");
            content.textContent =
                error.message || "Maaf, terjadi kesalahan saat menghubungi server.";

            console.error("Chatbot error:", error);

        } finally {
            sendButton.disabled = false;
            sendButton.textContent = "Kirim";
            chatInput.focus();
            scrollToBottom();
        }
    }

    // Form pengiriman pesan
    chatForm.addEventListener("submit", event => {
        event.preventDefault();
        sendMessage(chatInput.value);
    });

    // Tombol saran pertanyaan
    document.querySelectorAll(".chat-suggestions button")
        .forEach(button => {
            button.addEventListener("click", () => {
                sendMessage(button.dataset.message || "");
            });
        });
});
