import { competitionRanks } from '@viniaraujo68/plinth/table';
import { formatAverage, formatRate } from './format.svelte.js';
import { t } from './i18n.svelte.js';
import {
	availableMetrics,
	formatMetric,
	isAverage,
	metricDetail,
	metricSample,
	metricTitle,
	metricValue,
	rankValue,
	variantGroup
} from './metrics.js';
import { minimumMatchdays } from './presence.js';

/** @typedef {import('./types.js').PlayerRow} PlayerRow */
/** @typedef {import('./types.js').Goalkeeping} Goalkeeping */
/** @typedef {'highlights'|'scoring'|'team'|'streaks'|'goalkeepers'} BoardSection */

/**
 * @typedef {object} Board
 * @property {string} id
 * @property {BoardSection} section
 * @property {string} title
 * @property {string} label
 * @property {string} [hint]
 * @property {string} empty
 * @property {{ group: string, label: string }} [variant]
 * @property {boolean} [lowerWins]
 * @property {boolean} [moves]
 * @property {boolean} [phrase]
 * @property {(row: PlayerRow) => boolean} listed
 * @property {(row: PlayerRow) => boolean} qualifies
 * @property {(row: PlayerRow) => number|null} value
 * @property {(row: PlayerRow) => number} weight
 * @property {(row: PlayerRow) => string} display
 * @property {(row: PlayerRow) => string} [detail]
 * @property {string} [unrankedLabel]
 */

/**
 * @typedef {object} BoardContext
 * @property {PlayerRow[]} ranking
 * @property {import('./types.js').TrackingCoverage} coverage
 * @property {number} minimum
 * @property {import('./presence.js').Share} presence
 * @property {import('./metrics.js').Unit} unit
 * @property {import('./tracking.svelte.js').Tracking} tracking
 */

/** @type {BoardSection[]} */
export const BOARD_SECTIONS = ['highlights', 'scoring', 'team', 'streaks', 'goalkeepers'];

/** @type {{ section: BoardSection, metrics: import('./metrics.js').MetricId[] }[]} */
const LEADER_SECTIONS = [
	{
		section: 'highlights',
		metrics: [
			'win_rate',
			'titles',
			'title_rate',
			'mvp_count',
			'matchdays',
			'matches_per_matchday',
			'matches'
		]
	},
	{
		section: 'scoring',
		metrics: [
			'goals',
			'assists',
			'contributions',
			'top_scorer_matchdays',
			'top_assister_matchdays',
			'top_contributor_matchdays',
			'goal_share',
			'assist_share'
		]
	},
	{
		section: 'team',
		metrics: ['goal_difference', 'team_goals', 'goals_conceded', 'best_clean_sheet_streak']
	}
];

/** @param {import('./metrics.js').Metric} metric @param {BoardContext} context */
function metricMinimum(metric, { coverage, minimum }) {
	if (metric.needs === null) return minimum;
	return metric.needs === 'scorers' || metric.id === 'contributions'
		? coverage.min_qualifying_scorer_matchdays
		: coverage.min_qualifying_assist_matchdays;
}

/** @param {BoardContext} context @returns {Board[]} */
function leaderBoards(context) {
	const { unit, tracking, minimum } = context;
	const available = availableMetrics(tracking);

	/**
	 * @param {import('./metrics.js').Metric} metric
	 * @param {BoardSection} section
	 * @returns {Board}
	 */
	function leaderBoard(metric, section) {
		const group = variantGroup(metric.id);
		const needsSample = Boolean(metric.lowerWins) || isAverage(metric, unit);
		return {
			id: metric.id,
			section,
			title: metricTitle(metric, unit),
			label: t(`metric.${group?.id ?? metric.id}`),
			empty: t('leaders.empty'),
			variant: group
				? { group: group.id, label: t(`metric.variant.${metric.id}`) }
				: undefined,
			lowerWins: metric.lowerWins,
			moves: true,
			listed: (row) =>
				metric.outfield
					? row.outfield_matches > 0
					: metric.needs === null || metricSample(row, metric).days > 0,
			qualifies: (row) =>
				metric.outfield
					? !needsSample || row.outfield_matchdays >= minimum
					: rankValue(row, metric, unit) !== null,
			value: (row) => metricValue(row, metric, unit),
			weight: (row) => row.matches,
			display: (row) => formatMetric(metricValue(row, metric, unit), metric, unit),
			detail: (row) => metricDetail(row, metric),
			unrankedLabel: t('leaders.fewDays', { count: metricMinimum(metric, context) })
		};
	}

	return LEADER_SECTIONS.flatMap(({ section, metrics }) =>
		metrics.flatMap((id) => {
			const metric = available.find((candidate) => candidate.id === id);
			return metric ? [leaderBoard(metric, section)] : [];
		})
	);
}

/**
 * @param {{
 *   id: string,
 *   title: string,
 *   phrase: string,
 *   value: (row: PlayerRow) => number,
 *   hint?: string,
 *   eligible?: (row: PlayerRow) => boolean
 * }} streak
 * @returns {Board}
 */
function streakBoard({ id, title, phrase, value, hint, eligible = () => true }) {
	return {
		id,
		section: 'streaks',
		title,
		label: title,
		hint,
		empty: t('streaks.nobody'),
		phrase: true,
		listed: (row) => eligible(row) && value(row) > 0,
		qualifies: () => true,
		value,
		weight: (row) => row.matches,
		display: (row) => t(phrase, { count: value(row) })
	};
}

/** @param {BoardContext} context @returns {Board[]} */
function streakBoards({ tracking, minimum }) {
	const scoring = tracking.trackScorers
		? [
				streakBoard({
					id: 'goal_streak',
					title: t('streaks.scoring'),
					hint: t('streaks.scoringHint'),
					phrase: 'streaks.inARow',
					value: (row) => row.goal_streak ?? 0
				}),
				streakBoard({
					id: 'goal_drought',
					title: t('streaks.drought'),
					hint: t('streaks.droughtHint'),
					phrase: 'streaks.withoutScoring',
					value: (row) => row.goal_drought ?? 0,
					eligible: (row) => (row.goals ?? 0) > 0
				})
			]
		: [];
	return [
		...scoring,
		streakBoard({
			id: 'title_streak',
			title: t('streaks.titles'),
			phrase: 'streaks.inARow',
			value: (row) => row.title_streak
		}),
		streakBoard({
			id: 'presence_streak',
			title: t('streaks.presence'),
			phrase: 'streaks.inARow',
			value: (row) => row.presence_streak
		}),
		streakBoard({
			id: 'absent_matchdays',
			title: t('streaks.missing'),
			hint: t('streaks.missingHint', { count: minimum }),
			phrase: 'streaks.away',
			value: (row) => row.absent_matchdays,
			eligible: (row) => row.matchdays >= minimum
		})
	];
}

/** @param {PlayerRow} row */
const inGoal = (row) => /** @type {Goalkeeping} */ (row.goalkeeping);

/** @param {Goalkeeping} keeper */
const keeperMatches = (keeper) => t('common.matches', { count: keeper.matches });

const KEEPER_MATCHES_GROUP = 'goalkeeperMatches';

/**
 * @type {{
 *   id: string,
 *   title: string,
 *   variant?: string,
 *   lowerWins?: boolean,
 *   needsSample: boolean,
 *   value: (keeper: Goalkeeping) => number,
 *   format: (value: number) => string,
 *   detail: (keeper: Goalkeeping) => string
 * }[]}
 */
const KEEPER_BOARDS = [
	{
		id: 'goalkeepers_conceded',
		title: 'goalkeepers.sortConceded',
		lowerWins: true,
		needsSample: true,
		value: (keeper) => keeper.goals_conceded_per_match,
		format: formatAverage,
		detail: (keeper) =>
			t('metric.detail.goals_conceded', {
				count: keeper.goals_conceded,
				matches: keeperMatches(keeper)
			})
	},
	{
		id: 'goalkeepers_clean_sheets',
		title: 'goalkeepers.sortCleanSheets',
		needsSample: true,
		value: (keeper) => keeper.clean_sheet_rate,
		format: formatRate,
		detail: (keeper) =>
			t('goalkeepers.detailCleanSheets', {
				count: keeper.clean_sheets,
				matches: keeperMatches(keeper)
			})
	},
	{
		id: 'goalkeepers_win_rate',
		title: 'goalkeepers.sortWinRate',
		needsSample: true,
		value: (keeper) => keeper.win_rate,
		format: formatRate,
		detail: (keeper) =>
			t('metric.detailRate', { wins: keeper.wins, draws: keeper.draws, losses: keeper.losses })
	},
	{
		id: 'goalkeepers_matches_per_matchday',
		title: 'goalkeepers.sortMatchesPerMatchday',
		variant: 'metric.variant.matches_per_matchday',
		needsSample: true,
		value: (keeper) => keeper.matches / keeper.matchdays,
		format: formatAverage,
		detail: (keeper) =>
			t('metric.detailMatches', {
				count: keeper.matches,
				days: t('common.days', { count: keeper.matchdays })
			})
	},
	{
		id: 'goalkeepers_matches',
		title: 'goalkeepers.sortMatches',
		variant: 'metric.variant.matches',
		needsSample: false,
		value: (keeper) => keeper.matches,
		format: String,
		detail: (keeper) => t('metric.detailDays', { count: keeper.matchdays })
	}
];

/** @param {PlayerRow[]} ranking @param {import('./presence.js').Share} presence */
function goalkeeperMinimum(ranking, presence) {
	const days = ranking.map((row) => row.goalkeeping?.matchdays ?? 0);
	return minimumMatchdays(Math.max(0, ...days), presence);
}

/** @param {BoardContext} context @returns {Board[]} */
function goalkeeperBoards({ ranking, presence }) {
	const minimum = goalkeeperMinimum(ranking, presence);
	return KEEPER_BOARDS.map((board) => ({
		id: board.id,
		section: 'goalkeepers',
		title: t(board.title),
		label: t(board.variant ? 'goalkeepers.matches' : board.title),
		empty: t('leaders.empty'),
		variant: board.variant
			? { group: KEEPER_MATCHES_GROUP, label: t(board.variant) }
			: undefined,
		lowerWins: board.lowerWins,
		listed: (row) => row.goalkeeping !== null,
		qualifies: (row) => !board.needsSample || inGoal(row).matchdays >= minimum,
		value: (row) => board.value(inGoal(row)),
		weight: (row) => inGoal(row).matches,
		display: (row) => board.format(board.value(inGoal(row))),
		detail: (row) => board.detail(inGoal(row)),
		unrankedLabel: t('goalkeepers.fewDays', { count: minimum })
	}));
}

/** @param {BoardContext} context @returns {Board[]} */
export function playerBoards(context) {
	return [...leaderBoards(context), ...streakBoards(context), ...goalkeeperBoards(context)];
}

/** @typedef {{ row: PlayerRow, rank: number|null }} BoardEntry */

/**
 * @param {Board} board
 * @param {PlayerRow[]} rows
 * @param {string} locale
 * @returns {{ ranked: BoardEntry[], unranked: PlayerRow[] }}
 */
export function rankBoard(board, rows, locale) {
	const sign = board.lowerWins ? -1 : 1;
	const key = (/** @type {PlayerRow} */ row) => {
		const value = board.value(row);
		return value === null ? -Infinity : sign * value;
	};
	const order = (/** @type {PlayerRow} */ a, /** @type {PlayerRow} */ b) =>
		key(b) - key(a) || board.weight(b) - board.weight(a) || a.name.localeCompare(b.name, locale);
	const listed = rows.filter(board.listed);
	const ranked = listed.filter(board.qualifies).sort(order);
	const ranks = competitionRanks(ranked, board.value, locale);
	return {
		ranked: ranked.map((row, index) => ({ row, rank: ranks[index] })),
		unranked: listed.filter((row) => !board.qualifies(row)).sort(order)
	};
}

/** @param {Board} board @param {PlayerRow} row */
export function scoresOnBoard(board, row) {
	return Boolean(board.lowerWins) || (board.value(row) ?? 0) > 0;
}

/**
 * @param {Board[]} boards
 * @param {PlayerRow[]} rows
 * @param {number} playerId
 * @param {string} locale
 * @param {number} count
 */
export function playerBoardRanks(boards, rows, playerId, locale, count) {
	return boards
		.filter((board) => board.section !== 'streaks')
		.flatMap((board) => {
			const entry = rankBoard(board, rows, locale).ranked.find(
				({ row }) => row.player_id === playerId
			);
			if (!entry || entry.rank === null) return [];
			if (!scoresOnBoard(board, entry.row)) return [];
			return [{ board, rank: entry.rank, value: board.display(entry.row) }];
		})
		.sort((a, b) => a.rank - b.rank)
		.filter(
			(entry, index, all) =>
				!entry.board.variant ||
				all.findIndex((other) => other.board.variant?.group === entry.board.variant?.group) ===
					index
		)
		.slice(0, count);
}

/** @param {Board} board @param {BoardEntry[]} ranked @param {number} count */
export function boardPreview(board, ranked, count) {
	const scoring = ranked.filter(({ row }) => scoresOnBoard(board, row));
	const shown = scoring.slice(0, count);
	const last = shown.at(-1);
	const tiedOut = last ? scoring.slice(count).filter((entry) => entry.rank === last.rank).length : 0;
	return { shown, tiedOut };
}
