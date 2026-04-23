

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(on b1 b3)
(on b2 b7)
(on b3 b5)
(on b4 b2)
(on b5 b4)
(ontable b6)
(ontable b7)
(clear b1)
(clear b6)
)

(:goal
(and
(on b2 b3)
(on b3 b4)
(on b4 b5)
(on b5 b7)
(on b7 b6))
)
)


