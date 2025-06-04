const fetchNews = async () => {
    console.log("Fetching news...");
    var url = '/api/news'; // Update the URL to point to your Django endpoint

    try {
        let response = await fetch(url);
        let data = await response.json(); // Call response.json() as a function
        console.log(data);

        let str = "";

        for (let item of data.articles) {
            str += `

                    <div class="news-card">
                        <div class="news-header">
                            <img src="/static/assets/images/BBC.png" alt="BBC News">
                            <span>BBC News</span>
                        </div>
                        <div class="news-content">
                            <h3>${item.title}</h3>
                            <p>${item.description}</p>
                            <a href="${item.url}" class="read-more">Read more</a>
                        </div>
                    </div>
            `;
        }
        document.querySelector(".card-content").innerHTML = str;
    } catch (error) {
        console.error('Error fetching news:', error);
    }
}
fetchNews();