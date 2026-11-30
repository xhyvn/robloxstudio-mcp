--!strict
-- Shared ball-flight math so the server (timing) and clients (visuals) agree.

local Trajectory = {}

export type Flight = {
	start: Vector3,
	carry: Vector3, -- where the ball first touches down
	rest: Vector3, -- where it stops after bouncing
	apex: number,
	flightTime: number,
	bounceTime: number,
}

function Trajectory.build(start: Vector3, rest: Vector3, loft: number): Flight
	local delta = rest - start
	local flat = Vector3.new(delta.X, 0, delta.Z)
	local dist = flat.Magnitude
	local dir = if dist > 0 then flat.Unit else Vector3.new(0, 0, -1)
	local roll = math.min(dist * 0.06, 120)
	local carry = rest - dir * roll
	local apex = math.clamp(dist * loft, 12, 1400)
	local flightTime = math.clamp(1.2 + math.sqrt(dist) * 0.05, 1.3, 6.5)
	return {
		start = start,
		carry = carry,
		rest = rest,
		apex = apex,
		flightTime = flightTime,
		bounceTime = math.clamp(roll / 60, 0.35, 1.1),
	}
end

-- Total time until the ball comes to rest.
function Trajectory.totalTime(f: Flight): number
	return f.flightTime + f.bounceTime
end

-- Position at absolute time t (seconds since launch).
function Trajectory.positionAt(f: Flight, t: number): Vector3
	if t <= f.flightTime then
		local a = t / f.flightTime
		local p = f.start:Lerp(f.carry, a)
		return p + Vector3.new(0, 4 * f.apex * a * (1 - a), 0)
	end
	local b = math.clamp((t - f.flightTime) / f.bounceTime, 0, 1)
	local p = f.carry:Lerp(f.rest, 1 - (1 - b) ^ 2)
	-- two shrinking hops
	local hop: number
	if b < 0.6 then
		local k = b / 0.6
		hop = 4 * (f.apex * 0.06) * k * (1 - k)
	else
		local k = (b - 0.6) / 0.4
		hop = 4 * (f.apex * 0.02) * k * (1 - k)
	end
	return p + Vector3.new(0, hop, 0)
end

return Trajectory
