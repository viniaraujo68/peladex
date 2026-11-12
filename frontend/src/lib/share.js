import { formatMatchdayDate, formatRate } from './format.svelte.js';
import { t, teamName } from './i18n.svelte.js';

/**
 * @param {string} origin
 * @param {{ slug: string, visibility: string, share_token: string|null }} group
 */
export function groupShareLink(origin, group) {
	if (group.visibility === 'public') return `${origin}/g/${group.slug}`;
	if (group.share_token) return `${origin}/g/${group.slug}?t=${group.share_token}`;
	return '';
}

/** @param {string} value */
const capitalized = (value) => value.charAt(0).toUpperCase() + value.slice(1);

/**
 * @template {{ name: string }} Row
 * @param {Row[]} rows
 * @param {(row: Row) => number} count
 */
function leaders(rows, count) {
	if (rows.length === 0) return '';
	const best = count(rows[0]);
	const names = rows.filter((row) => count(row) === best).map((row) => row.name);
	return `${names.join(', ')} (${best})`;
}

/**
 * @param {import('./types.js').Matchday} matchday
 * @param {{ groupName: string, link: string, trackScorers: boolean, trackAssists: boolean }} context
 */
export function matchdayMessage(matchday, { groupName, link, trackScorers, trackAssists }) {
	const teams = new Map(
		matchday.standings.map((s) => [s.team_id, capitalized(teamName(s.name))])
	);
	const team = (/** @type {number|null} */ id) => (id === null ? '' : (teams.get(id) ?? ''));

	const lines = [`⚽ *${groupName}*`];
	lines.push(
		[`📅 ${formatMatchdayDate(matchday.date)}`, matchday.venue_name && `📍 ${matchday.venue_name}`]
			.filter(Boolean)
			.join(' · ')
	);
	lines.push('');

	const champion = team(matchday.champion_team_id);
	lines.push(champion ? `🏆 ${t('day.champion')}: *${champion}*` : `🤝 ${t('day.noChampion')}`);

	if (!matchday.single_game) {
		lines.push('', `*${t('share.table')}*`);
		matchday.standings.forEach((s, index) => {
			const points = t('share.points', { count: s.points });
			lines.push(`${index + 1}. ${team(s.team_id)} — ${points} (${formatRate(s.win_rate)})`);
		});
	}

	lines.push('', `*${t(matchday.single_game ? 'day.singleGame' : 'day.matches')}*`);
	for (const match of matchday.matches) {
		const home = team(match.home_team_id);
		const away = team(match.away_team_id);
		lines.push(`${home} ${match.home_score} x ${match.away_score} ${away}`);
		if (!trackScorers) continue;
		for (const teamId of [match.home_team_id, match.away_team_id]) {
			const goals = match.goals
				.filter((goal) => goal.team_id === teamId)
				.map((goal) => {
					if (goal.own_goal) return `${goal.player_name} (${t('day.ownGoal')})`;
					if (trackAssists && goal.assist_name) return `${goal.player_name} (${goal.assist_name})`;
					return goal.player_name;
				});
			if (goals.length) lines.push(`   ⚽ ${team(teamId)}: ${goals.join(', ')}`);
		}
	}

	const awards = [];
	if (trackScorers && matchday.top_scorers.length) {
		awards.push(`⚽ ${t('day.topScorer')}: ${leaders(matchday.top_scorers, (s) => s.goals)}`);
	}
	if (trackScorers && trackAssists && matchday.top_assisters.length) {
		awards.push(`🎯 ${t('day.topAssister')}: ${leaders(matchday.top_assisters, (s) => s.assists)}`);
	}
	if (matchday.mvp_name) awards.push(`⭐ ${t('day.mvp')}: *${matchday.mvp_name}*`);
	if (awards.length) lines.push('', ...awards);

	if (matchday.notes.trim()) lines.push('', `📝 ${matchday.notes.trim()}`);
	if (link) lines.push('', `🔗 ${link}`);

	return lines.join('\n');
}
