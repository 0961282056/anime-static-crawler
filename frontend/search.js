// Requires: settings, errors, data
const searchMethods = {
    searchMatches(index) {
        const keyword = this.searchKeyword.normalize('NFKC').toLowerCase().trim();
        return index.entries.filter(row =>
            this.matchesFilters(row.weekday, row.airing_status) &&
            [row.identity[1], row.identity[2], row.story]
                .some(value => value.normalize('NFKC').toLowerCase().includes(keyword)));
    },

    async loadSearchCards(matches, signal, previousCards = []) {
        const loaded = new Map(previousCards.map(anime => [anime.result_key, anime]));
        const missing = matches.filter(row => !loaded.has(JSON.stringify(row.identity)));
        const quarters = [...new Set(missing.map(row => row.quarters[0]))];
        const datasets = new Map();
        const controller = new AbortController();
        const abortSearch = () => controller.abort();
        signal.addEventListener('abort', abortSearch, {once: true});
        let next = 0;
        let stopped = false;
        const worker = async () => {
            while (!stopped && next < quarters.length) {
                if (signal.aborted) throw createAbortError();
                const quarter = quarters[next++];
                try {
                    const dataset = await this.getDataset(quarter, controller.signal);
                    const records = new Map(dataset.anime_list.map(anime => [JSON.stringify([anime.bangumi_id, anime.anime_name, anime.original_name || '', anime.external_ids?.bangumi || null]), anime]));
                    datasets.set(quarter, records);
                } catch (error) {
                    stopped = true;
                    throw error;
                }
            }
        };
        try {
            await Promise.all(Array.from({length: Math.min(4, quarters.length)}, worker));
        } catch (error) {
            controller.abort();
            throw error;
        } finally {
            signal.removeEventListener('abort', abortSearch);
        }
        if (signal.aborted) throw createAbortError();
        return matches.map(row => {
            const key = JSON.stringify(row.identity);
            if (loaded.has(key)) return loaded.get(key);
            const anime = datasets.get(row.quarters[0]).get(key);
            if (!anime) throw createDataError('SEARCH_VERSION', '搜尋資料已有更新，請重新載入頁面後再試。', {retryable: false});
            return {...anime, result_key: key, source_quarters: row.quarters.map(quarter => `${quarter.slice(0, 4)}年${quarter.slice(-1)}季`)};
        });
    },

    animeResultKey(anime) {
        return anime.result_key || anime.bangumi_id || anime.anime_name;
    },

    sourceQuarterLabel(anime) {
        return (anime.source_quarters || []).join('、');
    },

    changeSearchFilters() {
        if (this.searchKeyword.trim()) return this.loadData(false, false, {reuseIndex: true});
    },

    showMoreAnime(event) {
        if (this.loading || !this.hasMoreAnime) return;
        return this.loadData(false, false, {
            limit: this.visibleCount + SEARCH_PAGE_SIZE,
            reuseIndex: true,
            focusFrom: event && (event.detail === 0 || this.resultCount <= this.visibleCount + SEARCH_PAGE_SIZE)
                ? this.visibleAnime.length : null,
        });
    },

    get resultCount() {
        return this.searchKeyword.trim() && this.searchIndex
            ? this.searchMatches(this.searchIndex).length
            : this.filteredAnime.length;
    },

    get visibleAnime() {
        return this.searchKeyword.trim() ? this.filteredAnime.slice(0, this.visibleCount) : this.filteredAnime;
    },

    get hasMoreAnime() {
        return this.searchKeyword.trim().length > 0 && this.resultCount > this.visibleAnime.length;
    },

    matchesFilters(weekday, airingStatus) {
        const matchesDay = this.filterDay === '全部' || weekday === this.filterDay ||
            (weekday === '一至五' && ['一', '二', '三', '四', '五'].includes(this.filterDay));
        return matchesDay && (this.filterStatus === '全部' || airingStatus === this.filterStatus);
    },

    get filteredAnime() {
        let list = this.rawAnimeList.filter(item => this.matchesFilters(
            item.premiere_date || '無首播日期', item.episodes?.airing_status || 'unknown'));
        if (this.searchKeyword.trim()) {
            const keyword = this.searchKeyword.normalize('NFKC').toLowerCase().trim();
            list = list.filter(item => [item.anime_name, item.original_name, item.story]
                .some(value => typeof value === 'string' && value.normalize('NFKC').toLowerCase().includes(keyword)));
        }
        return list;
    }
};
